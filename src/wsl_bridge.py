from __future__ import annotations

import platform
import re
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class WSLResult:
    ok: bool
    command: str
    stdout: str
    stderr: str
    returncode: int


DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/",
    r"\bdd\b",
    r"\bmkfs\b",
    r"\bshutdown\b",
    r"\breboot\b",
    r":\(\)\s*\{:\|:&\};:",
]


def is_windows() -> bool:
    return platform.system().lower() == "windows"


def has_wsl() -> bool:
    return shutil.which("wsl.exe") is not None or shutil.which("wsl") is not None


def sanitize_text(text: str, max_chars: int = 8000) -> str:
    if not text:
        return ""

    # 去掉 ANSI 控制符
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)

    # 去掉 NUL 字符，这是 BadRequestError 的高发原因
    text = text.replace("\x00", "")

    # 只保留常规可显示字符、换行、制表符
    text = "".join(
        ch for ch in text
        if ch in "\n\r\t" or ord(ch) >= 32
    )

    text = text.strip()

    if len(text) > max_chars:
        text = text[:max_chars] + "\n...输出过长，已截断..."

    return text


def decode_bytes(data: bytes) -> str:
    if not data:
        return ""

    # Windows 的 wsl -l -q 经常是 UTF-16LE
    if b"\x00" in data[:100]:
        try:
            return sanitize_text(data.decode("utf-16-le", errors="ignore"))
        except Exception:
            pass

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return sanitize_text(data.decode("gbk", errors="replace"))
    # Legacy Windows diagnostics can also be valid UTF-8. Prefer Chinese only
    # for ambiguous runs of non-ASCII Latin symbols, never for normal WSL stdout.
    if re.search(r"[\u0080-\u024f]{2,}", text) and not re.search(r"[\u4e00-\u9fff]", text):
        try:
            legacy = data.decode("gbk")
            if re.search(r"[\u4e00-\u9fff]{2,}", legacy):
                text = legacy
        except UnicodeDecodeError:
            pass
    return sanitize_text(text)


def is_dangerous_command(command: str) -> bool:
    command = command.strip()
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command, flags=re.IGNORECASE):
            return True
    return False


def list_wsl_distros() -> list[str]:
    if not has_wsl():
        return []

    proc = subprocess.run(
        ["wsl", "-l", "-q"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
    )

    stdout = decode_bytes(proc.stdout)
    stderr = decode_bytes(proc.stderr)

    if proc.returncode != 0:
        raise RuntimeError(stderr or "执行 wsl -l -q 失败")

    distros = []
    for line in stdout.splitlines():
        name = sanitize_text(line)
        if not name:
            continue
        if name.lower() in {"docker-desktop-data"}:
            continue
        distros.append(name)

    return distros


def run_wsl_command(
    command: str,
    distro: str | None = None,
    workdir: str | None = None,
    timeout_sec: int = 60,
) -> WSLResult:
    if not has_wsl():
        return WSLResult(
            ok=False,
            command=command,
            stdout="",
            stderr="没有检测到 wsl 命令，请确认 Windows 已安装 WSL。",
            returncode=-1,
        )

    command = sanitize_text(command, max_chars=2000)

    if not command:
        return WSLResult(False, command, "", "命令不能为空。", -1)

    if is_dangerous_command(command):
        return WSLResult(
            ok=False,
            command=command,
            stdout="",
            stderr="这个命令具有较高破坏性，已拒绝执行。",
            returncode=-1,
        )

    bash_command = command

    if workdir:
        workdir = sanitize_text(workdir, max_chars=1000)
        safe_workdir = workdir.replace("'", "'\"'\"'")
        bash_command = f"cd '{safe_workdir}' && {command}"

    args = ["wsl"]

    if distro:
        distro = sanitize_text(distro, max_chars=200)
        args += ["-d", distro]

    args += ["--", "bash", "-lc", bash_command]

    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=max(5, int(timeout_sec)),
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return WSLResult(
            ok=False,
            command=command,
            stdout="",
            stderr=f"命令超过 {timeout_sec} 秒未结束，已终止。",
            returncode=-1,
        )
    except Exception as exc:
        return WSLResult(
            ok=False,
            command=command,
            stdout="",
            stderr=f"执行失败：{type(exc).__name__}: {exc}",
            returncode=-1,
        )

    stdout = decode_bytes(proc.stdout)
    stderr = decode_bytes(proc.stderr)

    return WSLResult(
        ok=proc.returncode == 0,
        command=command,
        stdout=stdout,
        stderr=stderr,
        returncode=proc.returncode,
    )