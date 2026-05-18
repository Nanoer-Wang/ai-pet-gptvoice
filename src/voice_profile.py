from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path
from typing import Dict


DEFAULT_GPT_SOVITS_API = "http://127.0.0.1:9880/tts"
DEFAULT_PROMPT_LANG = "zh"
DEFAULT_TEXT_LANG = "zh"


CORE_ENV_KEYS = [
    "OPENAI_API_KEY",
    "OPENAI_API_BASE",
    "LLM_MODEL_NAME",
    "PET_NAME",
]

VOICE_ENV_KEYS = [
    "VOICE_TTS_ENGINE",
    "GPT_SOVITS_API",
    "GPT_SOVITS_REF_AUDIO",
    "GPT_SOVITS_PROMPT_TEXT",
    "GPT_SOVITS_PROMPT_LANG",
    "GPT_SOVITS_TEXT_LANG",
    "GPT_SOVITS_TEXT_SPLIT_METHOD",
    "GPT_SOVITS_BATCH_SIZE",
    "GPT_SOVITS_SPEED_FACTOR",
    "GPT_SOVITS_TOP_K",
    "GPT_SOVITS_TOP_P",
    "GPT_SOVITS_TEMPERATURE",
    "GPT_SOVITS_REPETITION_PENALTY",
    "GPT_SOVITS_TIMEOUT",
    "GPT_SOVITS_CURRENT_VOICE",
]


AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}


def get_data_dir() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        data_dir = exe_dir / "AI宠物_data"
    else:
        data_dir = Path(__file__).resolve().parent.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_env_path() -> Path:
    return get_data_dir() / ".env"


def get_voice_dir() -> Path:
    voice_dir = get_data_dir() / "voices"
    voice_dir.mkdir(parents=True, exist_ok=True)
    return voice_dir


def read_env_file(path: Path | None = None) -> Dict[str, str]:
    path = path or get_env_path()
    values: Dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _seed_from_root_env_if_needed(values: Dict[str, str]) -> Dict[str, str]:
    if values:
        return values
    root_env = Path(__file__).resolve().parent.parent / ".env"
    if root_env.exists():
        return read_env_file(root_env)
    return values


def write_env_file(values: Dict[str, str], path: Path | None = None) -> None:
    path = path or get_env_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    ordered: list[str] = []
    for key in CORE_ENV_KEYS:
        if key in values and key not in ordered:
            ordered.append(key)
    for key in VOICE_ENV_KEYS:
        if key in values and key not in ordered:
            ordered.append(key)

    lines: list[str] = []
    for key in ordered:
        lines.append(f"{key}={values[key]}")
        if key == "PET_NAME":
            lines.append("")
            lines.append("# GPT-SoVITS / 语音配置")

    extra_keys = sorted(k for k in values if k not in ordered)
    if extra_keys:
        lines.append("")
        lines.append("# 其他高级配置")
        for key in extra_keys:
            lines.append(f"{key}={values[key]}")

    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def update_env(updates: Dict[str, str]) -> Dict[str, str]:
    values = _seed_from_root_env_if_needed(read_env_file())
    values.update({k: str(v) for k, v in updates.items() if v is not None})
    write_env_file(values)
    for key, value in values.items():
        os.environ[key] = value
    return values


def normalize_gpt_sovits_api(api_url: str | None) -> str:
    url = (api_url or DEFAULT_GPT_SOVITS_API).strip().rstrip("/")
    if not url:
        return DEFAULT_GPT_SOVITS_API
    if not url.endswith("/tts"):
        url += "/tts"
    return url


def install_voice_profile(
    source_audio_path: str | Path,
    prompt_text: str,
    api_url: str | None = None,
    prompt_lang: str = DEFAULT_PROMPT_LANG,
    text_lang: str = DEFAULT_TEXT_LANG,
    speed_factor: float | str = "1.08",
) -> Dict[str, str]:
    """复制参考音频到数据目录，并把它设置为当前 GPT-SoVITS 宠物声音。"""
    source = Path(source_audio_path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"参考音频不存在：{source}")
    if source.suffix.lower() not in AUDIO_EXTS:
        raise ValueError("请选择 wav/mp3/flac/ogg/m4a/aac 等音频文件")
    prompt_text = (prompt_text or "").strip()
    if not prompt_text:
        raise ValueError("请填写参考音频实际说的文字，否则 GPT-SoVITS 很难稳定克隆语气")

    safe_stem = "pet_voice"
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    target = get_voice_dir() / f"{safe_stem}_{timestamp}{source.suffix.lower()}"
    shutil.copy2(source, target)

    updates = {
        "VOICE_TTS_ENGINE": "gpt_sovits",
        "GPT_SOVITS_API": normalize_gpt_sovits_api(api_url),
        "GPT_SOVITS_REF_AUDIO": str(target.resolve()),
        "GPT_SOVITS_PROMPT_TEXT": prompt_text,
        "GPT_SOVITS_PROMPT_LANG": prompt_lang or DEFAULT_PROMPT_LANG,
        "GPT_SOVITS_TEXT_LANG": text_lang or DEFAULT_TEXT_LANG,
        "GPT_SOVITS_TEXT_SPLIT_METHOD": os.getenv("GPT_SOVITS_TEXT_SPLIT_METHOD", "cut5"),
        "GPT_SOVITS_BATCH_SIZE": os.getenv("GPT_SOVITS_BATCH_SIZE", "1"),
        "GPT_SOVITS_SPEED_FACTOR": str(speed_factor or os.getenv("GPT_SOVITS_SPEED_FACTOR", "1.08")),
        "GPT_SOVITS_TOP_K": os.getenv("GPT_SOVITS_TOP_K", "5"),
        "GPT_SOVITS_TOP_P": os.getenv("GPT_SOVITS_TOP_P", "1"),
        "GPT_SOVITS_TEMPERATURE": os.getenv("GPT_SOVITS_TEMPERATURE", "1"),
        "GPT_SOVITS_REPETITION_PENALTY": os.getenv("GPT_SOVITS_REPETITION_PENALTY", "1.35"),
        "GPT_SOVITS_TIMEOUT": os.getenv("GPT_SOVITS_TIMEOUT", "60"),
        "GPT_SOVITS_CURRENT_VOICE": target.name,
    }
    update_env(updates)
    return updates


def switch_to_edge_tts() -> Dict[str, str]:
    return update_env({"VOICE_TTS_ENGINE": "edge"})


def current_voice_summary() -> str:
    engine = os.getenv("VOICE_TTS_ENGINE", "edge").strip() or "edge"
    if engine.lower() in {"gpt_sovits", "gpt-sovits", "sovits"}:
        audio = os.getenv("GPT_SOVITS_REF_AUDIO", "").strip()
        api = os.getenv("GPT_SOVITS_API", DEFAULT_GPT_SOVITS_API)
        if audio:
            return f"GPT-SoVITS：{Path(audio).name}（{api}）"
        return f"GPT-SoVITS：尚未选择参考音频（{api}）"
    if engine.lower() == "edge":
        return "Edge TTS 兜底音色"
    return f"{engine} 音色"
