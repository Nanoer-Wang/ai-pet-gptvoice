"""
首次运行配置对话框

当未检测到 API Key 时弹出，引导用户填入：
- API Key
- API Base URL（默认 DeepSeek）
- 模型名称
- 宠物名字

本窗口使用“可滚动表单 + 固定底部按钮”布局，避免在小屏幕或高 DPI
环境下底部内容 / 确定按钮不可见。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import customtkinter as ctk


DEFAULT_API_BASE = "https://api.deepseek.com/v1"
DEFAULT_MODEL_NAME = "deepseek-v4-flash"
DEFAULT_PET_NAME = "小宠"


def _get_env_path() -> Path:
    """获取 .env 文件路径（持久化位置）

    打包后：exe 同级的 AI宠物_data/.env
    源码运行：项目根目录的 data/.env
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        data_dir = exe_dir / "AI宠物_data"
    else:
        data_dir = Path(__file__).resolve().parent.parent.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / ".env"


def _read_env_file(path: Path) -> dict[str, str]:
    """读取简单 KEY=VALUE 格式的 .env，保留已有语音等配置。"""
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _write_env_file(path: Path, values: dict[str, str]) -> None:
    """写回 .env。把核心配置放在前面，其余配置继续保留。"""
    ordered_keys = ["OPENAI_API_KEY", "OPENAI_API_BASE", "LLM_MODEL_NAME", "PET_NAME"]
    lines: list[str] = []

    for key in ordered_keys:
        if key in values:
            lines.append(f"{key}={values[key]}")

    extra_keys = sorted(k for k in values if k not in ordered_keys)
    if extra_keys:
        lines.append("")
        lines.append("# 其他高级配置 / 语音配置")
        for key in extra_keys:
            lines.append(f"{key}={values[key]}")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def save_env(
    api_key: str,
    api_base: str,
    model_name: str,
    pet_name: str = "",
):
    """保存配置到 .env 文件，并同步到当前进程环境变量。"""
    env_path = _get_env_path()
    values = _read_env_file(env_path)

    # 首次运行时 data/.env 可能还不存在。此时先读取项目根目录下的
    # .env 模板，把语音、识别等高级配置一起带入持久化配置，避免用户
    # 只填 API 后丢失上一版预设的萌系 TTS / STT 参数。
    if not values:
        root_env = Path(__file__).resolve().parent.parent.parent / ".env"
        values = _read_env_file(root_env)

    values["OPENAI_API_KEY"] = api_key
    values["OPENAI_API_BASE"] = api_base or DEFAULT_API_BASE
    values["LLM_MODEL_NAME"] = model_name or DEFAULT_MODEL_NAME
    values["PET_NAME"] = pet_name or DEFAULT_PET_NAME

    _write_env_file(env_path, values)

    for key, value in values.items():
        os.environ[key] = value


def _make_labeled_entry(
    parent: ctk.CTkBaseClass,
    label_text: str,
    placeholder: str,
    default: str = "",
    show: str | None = None,
) -> ctk.CTkEntry:
    """创建一个带标题和输入框的表单项。"""
    ctk.CTkLabel(
        parent,
        text=label_text,
        font=("Microsoft YaHei", 12, "bold"),
        anchor="w",
    ).pack(fill="x", pady=(12, 4))

    entry = ctk.CTkEntry(parent, placeholder_text=placeholder, height=38, show=show)
    if default:
        entry.insert(0, default)
    entry.pack(fill="x")
    return entry


def show_config_dialog():
    """显示配置对话框（模态），配置完成后返回 True。"""
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    root.title("🐾 AI 宠物 - 首次配置")

    # 高 DPI / 小屏幕下固定 480 高度很容易遮住“宠物名字”和按钮。
    # 这里根据屏幕高度自适应，并允许用户拖拽调整窗口大小。
    root.update_idletasks()
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    width = min(620, max(540, screen_w - 120))
    height = min(700, max(560, screen_h - 120))
    x = max(20, (screen_w - width) // 2)
    y = max(20, (screen_h - height) // 2)
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.minsize(520, 520)
    root.resizable(True, True)

    root.grid_columnconfigure(0, weight=1)
    root.grid_rowconfigure(1, weight=1)

    header = ctk.CTkFrame(root, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 8))

    ctk.CTkLabel(
        header,
        text="🐾 欢迎来到 AI 宠物世界！",
        font=("Microsoft YaHei", 22, "bold"),
    ).pack(anchor="w")

    ctk.CTkLabel(
        header,
        text="首次使用需要完成下面的配置。表单区域可以滚动，底部按钮会一直固定显示。",
        font=("Microsoft YaHei", 12),
        text_color="#A0AEC0",
        wraplength=540,
        justify="left",
    ).pack(anchor="w", pady=(6, 0))

    body = ctk.CTkScrollableFrame(root, corner_radius=14)
    body.grid(row=1, column=0, sticky="nsew", padx=24, pady=(6, 8))
    body.grid_columnconfigure(0, weight=1)

    fields: dict[str, ctk.CTkEntry] = {}

    fields["api_key"] = _make_labeled_entry(
        body,
        "API Key *",
        "例如：sk-...",
        show="*",
    )

    ctk.CTkLabel(
        body,
        text="推荐：DeepSeek 控制台获取 API Key。国内网络通常比 Google 相关接口更稳定。",
        font=("Microsoft YaHei", 10),
        text_color="#7C8794",
        anchor="w",
        wraplength=520,
        justify="left",
    ).pack(fill="x", pady=(5, 2))

    fields["api_base"] = _make_labeled_entry(
        body,
        "API 地址",
        DEFAULT_API_BASE,
        DEFAULT_API_BASE,
    )

    fields["model_name"] = _make_labeled_entry(
        body,
        "模型名称",
        DEFAULT_MODEL_NAME,
        DEFAULT_MODEL_NAME,
    )

    fields["pet_name"] = _make_labeled_entry(
        body,
        "宠物名字",
        "给它起个名字，例如：Doro、小毛球、奶团子",
        DEFAULT_PET_NAME,
    )

    ctk.CTkLabel(
        body,
        text="配置完成后点击底部“确定并启动”。以后也可以在聊天面板里重新给宠物起名。",
        font=("Microsoft YaHei", 11),
        text_color="#A0AEC0",
        anchor="w",
        wraplength=520,
        justify="left",
    ).pack(fill="x", pady=(14, 12))

    footer = ctk.CTkFrame(root, fg_color="transparent")
    footer.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 22))
    footer.grid_columnconfigure(0, weight=1)
    footer.grid_columnconfigure(1, weight=1)

    result = {"saved": False}
    status_label = ctk.CTkLabel(
        footer,
        text="",
        font=("Microsoft YaHei", 11),
        anchor="w",
    )
    status_label.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

    def on_save():
        api_key = fields["api_key"].get().strip()
        api_base = fields["api_base"].get().strip() or DEFAULT_API_BASE
        model_name = fields["model_name"].get().strip() or DEFAULT_MODEL_NAME
        pet_name = fields["pet_name"].get().strip() or DEFAULT_PET_NAME

        if not api_key:
            status_label.configure(text="⚠️ 请先填写 API Key，再点击确定。", text_color="#F87171")
            fields["api_key"].focus_set()
            return

        try:
            save_env(api_key, api_base, model_name, pet_name)
        except Exception as exc:
            status_label.configure(text=f"❌ 保存失败：{type(exc).__name__}: {exc}", text_color="#F87171")
            return

        result["saved"] = True
        status_label.configure(text="✅ 配置已保存，正在启动宠物…", text_color="#34D399")
        ok_btn.configure(state="disabled", text="正在启动…")
        cancel_btn.configure(state="disabled")
        root.after(350, root.destroy)

    def on_cancel():
        result["saved"] = False
        root.destroy()

    ok_btn = ctk.CTkButton(
        footer,
        text="确定并启动",
        height=40,
        font=("Microsoft YaHei", 13, "bold"),
        command=on_save,
    )
    ok_btn.grid(row=1, column=0, sticky="ew", padx=(0, 6))

    cancel_btn = ctk.CTkButton(
        footer,
        text="取消 / 退出",
        height=40,
        font=("Microsoft YaHei", 12),
        fg_color="#444444",
        hover_color="#555555",
        command=on_cancel,
    )
    cancel_btn.grid(row=1, column=1, sticky="ew", padx=(6, 0))

    root.bind("<Return>", lambda _event: on_save())
    root.bind("<Escape>", lambda _event: on_cancel())
    fields["api_key"].focus_set()

    root.mainloop()
    return result["saved"]
