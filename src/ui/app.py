from __future__ import annotations

import traceback

import math
import os
import random
import shutil
import threading
import tempfile
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk

try:
    from tkinterdnd2 import COPY, DND_FILES, TkinterDnD
except Exception:
    COPY = "copy"
    DND_FILES = None
    TkinterDnD = None

from src.config import DATA_DIR
from src.pet_graph import PetBrain
from src.voice import VoiceService
from src.voice_profile import (
    DEFAULT_GPT_SOVITS_API,
    current_voice_summary,
    install_voice_profile,
    normalize_gpt_sovits_api,
    switch_to_edge_tts,
)

from .chat_panel import ChatPanel
from .pet_display import PetDisplay


class PetApp(ctk.CTk):
    POLL_MS = 3000

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.chat_reasoning_btn = None
        self._dnd_enabled = self._init_dnd()
        self.brain = PetBrain()
        self._running = True
        self._drag_start = (0, 0)
        self._drag_press = (0, 0)
        self._drag_moved = False
        self._bubble_after: str | None = None
        self.chat_window: ctk.CTkToplevel | None = None
        self.chat_panel: ChatPanel | None = None
        self.chat_voice_btn: ctk.CTkButton | None = None
        self.reasoning_btn: ctk.CTkButton | None = None
        self.voice = VoiceService(
            on_text=self._on_voice_text,
            on_status=self._on_voice_status,
            on_state_change=self._on_voice_state_change,
        )

        self._build_pet_window()
        self._mode_colors = {k: self.reasoning_btn.cget(k) for k in ("fg_color", "hover_color")}
        self._refresh_reasoning_buttons()
        self._refresh_display()
        self._schedule_tick()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(250, self._play_entrance_scene)
    def _toggle_reasoning_mode(self) -> None:
        enabled = self.brain.toggle_reasoning_mode()
        self._refresh_reasoning_buttons()

        if enabled:
            text = "已切换到推理模式。复杂任务、WSL、数据分析和多步工具调用会更稳一些。"
        else:
            text = "已切换到普通模式。现在会更快、更适合日常聊天。"

        self._set_status(text)
        self._show_bubble(text, auto_hide_ms=4500)

        if self.chat_panel and self.chat_panel.winfo_exists():
            self.chat_panel.add_message("pet", text)

    def _refresh_reasoning_buttons(self) -> None:
        enabled = self.brain.reasoning_mode
        text = "当前：推理模式" if enabled else "当前：普通模式"

        fg_color = "#7f1d1d" if enabled else None
        hover_color = "#991b1b" if enabled else None

        if hasattr(self, "reasoning_btn") and self.reasoning_btn.winfo_exists():
            if enabled:
                self.reasoning_btn.configure(text=text, fg_color=fg_color, hover_color=hover_color)
            else:
                self.reasoning_btn.configure(text=text, **self._mode_colors)

        if self.chat_reasoning_btn and self.chat_reasoning_btn.winfo_exists():
            if enabled:
                self.chat_reasoning_btn.configure(text=text, fg_color=fg_color, hover_color=hover_color)
            else:
                self.chat_reasoning_btn.configure(text=text, **self._mode_colors)

    def _build_pet_window(self) -> None:
        self.title("AI 桌面宠物")
        self.window_width = 270
        self.window_height = 640
        self.window_target_x = 80
        self.window_target_y = 120
        self.geometry(f"{self.window_width}x{self.window_height}+{-self.window_width - 60}+{self.window_target_y}")
        self.minsize(self.window_width, 580)
        self.resizable(True, True)
        self.attributes("-topmost", True)
        # 无边框窗口需要自己提供退出按钮。
        self.overrideredirect(True)

        self.main = ctk.CTkFrame(self, corner_radius=18)
        self.main.pack(fill="both", expand=True, padx=6, pady=6)
        self.main.bind("<ButtonPress-1>", self._start_drag)
        self.main.bind("<B1-Motion>", self._drag)

        title_bar = ctk.CTkFrame(self.main, fg_color="transparent", height=30)
        title_bar.pack(fill="x", padx=10, pady=(8, 0))
        title_bar.bind("<ButtonPress-1>", self._start_drag)
        title_bar.bind("<B1-Motion>", self._drag)

        title_label = ctk.CTkLabel(title_bar, text="AI 桌面宠物", font=("Microsoft YaHei", 12, "bold"))
        title_label.pack(side="left")
        title_label.bind("<ButtonPress-1>", self._start_drag)
        title_label.bind("<B1-Motion>", self._drag)

        ctk.CTkButton(
            title_bar,
            text="退出",
            width=54,
            height=24,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            command=self._on_close,
        ).pack(side="right")

        self.bubble_label = ctk.CTkLabel(
            self.main,
            text="",
            font=("Microsoft YaHei", 11),
            text_color="#E5E7EB",
            fg_color="#111827",
            corner_radius=12,
            wraplength=220,
            justify="left",
            anchor="w",
            height=44,
        )
        self.bubble_label.pack(fill="x", padx=10, pady=(6, 2))

        controls = ctk.CTkFrame(self.main, fg_color="transparent")
        controls.pack(fill="x", padx=10, pady=(0, 6))
        for col in range(2):
            controls.grid_columnconfigure(col, weight=1, uniform="controls")

        ctk.CTkButton(controls, text="聊天", height=30, command=self._open_chat).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        ctk.CTkButton(controls, text="喂食", height=30, command=self._action_feed).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        ctk.CTkButton(controls, text="玩耍", height=30, command=self._action_play).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
        ctk.CTkButton(controls, text="休息", height=30, command=self._action_sleep).grid(row=1, column=1, sticky="ew", padx=3, pady=3)
        self.skill_btn = ctk.CTkButton(
            controls,
            text="添加 Skill（选择文件夹）",
            height=30,
            font=("Microsoft YaHei", 12),
            command=self._load_skill,
        )
        self.skill_btn.grid(row=2, column=0, columnspan=2, sticky="ew", padx=3, pady=3)
        self._setup_skill_drop_targets()

        self.pet_display = PetDisplay(self.main, pet_name=self.brain.state.display_name, compact=True)
        self.pet_display.pack(fill="x", padx=8, pady=(0, 0))
        self.pet_display.enable_drag(self._start_drag, self._drag, self._maybe_pet_interaction)

        self.voice_btn = ctk.CTkButton(
            self.main,
            text="开始语音交互",
            height=32,
            font=("Microsoft YaHei", 12, "bold"),
            command=self._toggle_voice,
        )
        self.voice_btn.pack(fill="x", padx=12, pady=(0, 6))
        self._voice_button_default = {
            "fg_color": self.voice_btn.cget("fg_color"),
            "hover_color": self.voice_btn.cget("hover_color"),
        }

        self.voice_profile_btn = ctk.CTkButton(
            self.main,
            text="声音设置 / 更换声音",
            height=32,
            font=("Microsoft YaHei", 12),
            command=self._open_voice_settings,
        )
        self.voice_profile_btn.pack(fill="x", padx=12, pady=(0, 6))

        self.reasoning_btn = ctk.CTkButton(
            self.main,
            text="当前：普通模式",
            height=32,
            font=("Microsoft YaHei", 12),
            command=self._toggle_reasoning_mode,
        )
        self.reasoning_btn.pack(fill="x", padx=12, pady=(0, 6))

        self.status_label = ctk.CTkLabel(self.main, text="", font=("Microsoft YaHei", 10), text_color="#9AA6B2")
        self.status_label.pack(fill="x", padx=10, pady=(0, 8))

        self.bind("<Double-Button-1>", lambda _event: self._open_chat())
        self.bind("<Button-3>", lambda _event: self._open_chat())

    def _init_dnd(self) -> bool:
        if TkinterDnD is None:
            return False
        try:
            self.TkdndVersion = TkinterDnD._require(self)
            return True
        except Exception:
            return False

    def _setup_skill_drop_targets(self) -> None:
        if not self._dnd_enabled or DND_FILES is None:
            return
        for widget in (self, self.main, self.skill_btn.master, self.skill_btn):
            try:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<DropEnter>>", self._on_skill_drop_enter, add="+")
                widget.dnd_bind("<<DropPosition>>", self._on_skill_drop_enter, add="+")
                widget.dnd_bind("<<Drop>>", self._on_skill_drop, add="+")
            except Exception:
                continue
        self.skill_btn.configure(text="添加 Skill（选择/拖入文件夹）")

    def _on_skill_drop_enter(self, _event):
        self._set_status("松开鼠标即可添加本地 skill 文件夹")
        return COPY

    def _on_skill_drop(self, event):
        paths = self._split_drop_paths(getattr(event, "data", ""))
        if not paths:
            self._show_bubble("没有识别到拖入的文件夹", auto_hide_ms=5000)
            return COPY
        self._handle_skill_sources(paths)
        return COPY

    def _split_drop_paths(self, data: str) -> list[Path]:
        if not data:
            return []
        try:
            raw_paths = self.tk.splitlist(data)
        except Exception:
            raw_paths = (data,)
        return [Path(path).expanduser() for path in raw_paths if str(path).strip()]

    def _open_chat(self) -> None:
        if self.chat_window and self.chat_window.winfo_exists():
            self.chat_window.focus()
            return
        self.chat_window = ctk.CTkToplevel(self)
        self.chat_window.title("陪伴面板")
        self.chat_window.geometry("540x640")
        self.chat_window.attributes("-topmost", True)

        toolbar = ctk.CTkFrame(self.chat_window, fg_color="transparent")
        toolbar.pack(fill="x", padx=8, pady=(8, 0))
        for col in range(4):
            toolbar.grid_columnconfigure(col, weight=1, uniform="toolbar")
        ctk.CTkButton(toolbar, text="给它起名", command=self._ask_pet_name).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        ctk.CTkButton(toolbar, text="告诉它主人名", command=self._ask_owner_name).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        ctk.CTkButton(toolbar, text="重载 Skill", command=self._reload_skills).grid(row=0, column=2, sticky="ew", padx=3, pady=3)
        self.chat_voice_btn = ctk.CTkButton(toolbar, text="开始语音交互", command=self._toggle_voice)
        self.chat_voice_btn.grid(row=0, column=3, sticky="ew", padx=3, pady=3)
        ctk.CTkButton(toolbar, text="更换声音", command=self._open_voice_settings).grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=3, pady=3
        )
        ctk.CTkButton(toolbar, text="试听当前声音", command=self._test_pet_voice).grid(
            row=1, column=2, columnspan=2, sticky="ew", padx=3, pady=3
        )
        self.chat_reasoning_btn = ctk.CTkButton(
            toolbar,
            text="当前：普通模式",
            command=self._toggle_reasoning_mode,
        )
        self.chat_reasoning_btn.grid(
            row=2,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=3,
            pady=3,
        )
        self._configure_voice_buttons(self.voice.running)

        self.chat_panel = ChatPanel(self.chat_window)
        self.chat_panel.pack(fill="both", expand=True, padx=8, pady=8)
        self.chat_panel.on_send_callback = self._on_user_message
        self.chat_panel.set_pet_name(self.brain.state.display_name)
        self.chat_panel.add_message("pet", self._welcome_text())
        self._refresh_reasoning_buttons()
        
    def _welcome_text(self) -> str:
        if not self.brain.state.name:
            return "你好呀...我还没有正式名字。可以先给我起个名字，然后我会记住你。"
        return f"我在这里，{self.brain.state.owner_display_name}。点击“开始语音交互”后可以直接和我连续说话。"

    def _on_user_message(self, text: str) -> None:
        if self.chat_panel and self.chat_panel.winfo_exists():
            self.chat_panel.add_message("user", text)

        def do_chat() -> None:
            try:
                reply = self.brain.chat(text)
            except Exception as exc:
                traceback.print_exc()
                reply = f"我刚刚有点卡住了：{type(exc).__name__}"
            if self._running:
                self.after(0, lambda: self._on_reply(reply))

        self._set_status("宠物正在思考...")
        self.pet_display.animate("talk")
        threading.Thread(target=do_chat, daemon=True).start()

    def _on_voice_text(self, text: str) -> None:
        # 该回调来自语音线程，所有 UI 操作必须切回 Tk 主线程。
        self.after(0, lambda: self._handle_voice_text(text))

    def _handle_voice_text(self, text: str) -> None:
        if not self.voice.running:
            return
        self._open_chat()
        self._show_bubble(f"我听到啦：{text[:36]}", auto_hide_ms=4500)
        self._set_status(f"识别到：{text[:24]}")
        self._on_user_message(text)

    def _on_reply(self, reply: str) -> None:
        if self.chat_panel and self.chat_panel.winfo_exists():
            self.chat_panel.set_pet_name(self.brain.state.display_name)
            self.chat_panel.add_message("pet", reply)
            self.chat_panel.on_response_ready()

        self._show_bubble(reply, auto_hide_ms=6500)
        self.pet_display.animate("talk")
        if self.voice.running:
            # 先播放回复，播放结束后再恢复监听，避免 TTS 被麦克风重新识别。
            self.voice.speak(reply, on_done=self.voice.resume)
        else:
            self._set_status("就绪")

        self._refresh_display()

    def _action_feed(self) -> None:
        self.brain.feed()
        self._pet_says("嗷呜！好吃好吃，主人最好啦~", animation="eat", maybe_speak=True)

    def _action_play(self) -> None:
        self.brain.play()
        self._pet_says("欸嘿嘿，和主人玩耍最开心啦！", animation="play", maybe_speak=True)

    def _action_sleep(self) -> None:
        self.brain.sleep()
        self._pet_says("我眯一小会儿，醒来继续黏着主人。", animation="sleep", maybe_speak=False)

    def _action_pet(self) -> None:
        self.brain.pet()
        text = random.choice(
            [
                "呜哇，被主人摸摸头了！",
                "再摸一下嘛，嘿嘿~",
                "主人手心好暖，感觉充满电了！",
                "欸嘿，亲密度偷偷上涨中。",
            ]
        )
        self._pet_says(text, animation="pet", maybe_speak=False)

    def _pet_says(self, text: str, animation: str = "talk", maybe_speak: bool = False) -> None:
        self._show_bubble(text)
        if self.chat_panel and self.chat_panel.winfo_exists():
            self.chat_panel.set_pet_name(self.brain.state.display_name)
            self.chat_panel.add_message("pet", text)
        self.pet_display.animate(animation)
        if maybe_speak and os.getenv("PET_SPEAK_ON_ACTION", "0").lower() in {"1", "true", "yes"}:
            self.voice.speak(text, cute=True)
        self._refresh_display()

    def _toggle_voice(self) -> None:
        if self.voice.running:
            self.voice.stop()
            self._set_status("语音交互已结束")
            return

        self._open_chat()
        if self.chat_panel and self.chat_panel.winfo_exists():
            self.chat_panel.add_message(
                "pet",
                "语音交互已开启。你现在可以直接说话；结束时点击“结束语音交互”。",
            )
        self.voice.start()
        self._set_status("正在启动语音交互...")

    def _configure_voice_buttons(self, running: bool) -> None:
        text = "结束语音交互" if running else "开始语音交互"
        fg_color = "#7f1d1d" if running else None
        hover_color = "#991b1b" if running else None

        if hasattr(self, "voice_btn") and self.voice_btn.winfo_exists():
            if running:
                self.voice_btn.configure(text=text, fg_color=fg_color, hover_color=hover_color)
            else:
                self.voice_btn.configure(text=text, **self._voice_button_default)

        if self.chat_voice_btn and self.chat_voice_btn.winfo_exists():
            if running:
                self.chat_voice_btn.configure(text=text, fg_color=fg_color, hover_color=hover_color)
            else:
                self.chat_voice_btn.configure(text=text, **self._voice_button_default)

    def _on_voice_status(self, text: str) -> None:
        try:
            self.after(0, lambda: self._set_status(text))
        except Exception:
            pass

    def _on_voice_state_change(self, running: bool) -> None:
        try:
            self.after(0, lambda: self._configure_voice_buttons(running))
        except Exception:
            pass

    def _open_voice_settings(self) -> None:
        """打开 GPT-SoVITS 声音设置窗口。

        用户可以上传/替换参考音频，并填写该音频的逐字文本。保存后，
        动态聊天和启动问候都会优先调用本地 GPT-SoVITS API。
        """
        win = ctk.CTkToplevel(self)
        win.title("宠物声音设置 - GPT-SoVITS")
        win.geometry("620x600")
        win.minsize(560, 520)
        win.attributes("-topmost", True)
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(1, weight=1)

        selected_audio = {"path": os.getenv("GPT_SOVITS_REF_AUDIO", "").strip()}

        header = ctk.CTkFrame(win, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 8))
        ctk.CTkLabel(
            header,
            text="给宠物换声音",
            font=("Microsoft YaHei", 20, "bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="上传一段你有权使用的参考音频，并填写这段音频实际说的话。保存后，桌宠会调用本地 GPT-SoVITS API 合成新声音。",
            font=("Microsoft YaHei", 11),
            text_color="#A0AEC0",
            wraplength=560,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        body = ctk.CTkScrollableFrame(win, corner_radius=14)
        body.grid(row=1, column=0, sticky="nsew", padx=20, pady=(4, 8))
        body.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(body, text="当前声音", font=("Microsoft YaHei", 12, "bold"), anchor="w").pack(fill="x", pady=(8, 4))
        current_label = ctk.CTkLabel(
            body,
            text=current_voice_summary(),
            font=("Microsoft YaHei", 11),
            text_color="#D1D5DB",
            anchor="w",
            wraplength=540,
            justify="left",
        )
        current_label.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(body, text="GPT-SoVITS API 地址", font=("Microsoft YaHei", 12, "bold"), anchor="w").pack(fill="x", pady=(8, 4))
        api_entry = ctk.CTkEntry(body, height=36)
        api_entry.insert(0, normalize_gpt_sovits_api(os.getenv("GPT_SOVITS_API", DEFAULT_GPT_SOVITS_API)))
        api_entry.pack(fill="x")

        ctk.CTkLabel(
            body,
            text="先在 GPT-SoVITS 目录启动：python api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml",
            font=("Microsoft YaHei", 10),
            text_color="#7C8794",
            wraplength=540,
            justify="left",
        ).pack(fill="x", pady=(5, 10))

        ctk.CTkLabel(body, text="参考音频", font=("Microsoft YaHei", 12, "bold"), anchor="w").pack(fill="x", pady=(8, 4))
        audio_label = ctk.CTkLabel(
            body,
            text=selected_audio["path"] or "尚未选择音频",
            font=("Microsoft YaHei", 10),
            text_color="#D1D5DB",
            anchor="w",
            wraplength=540,
            justify="left",
        )
        audio_label.pack(fill="x", pady=(0, 6))

        def choose_audio() -> None:
            try:
                win.attributes("-topmost", False)
                path = filedialog.askopenfilename(
                    parent=win,
                    title="选择参考音频",
                    filetypes=[
                        ("音频文件", "*.wav *.mp3 *.flac *.ogg *.m4a *.aac"),
                        ("所有文件", "*.*"),
                    ],
                )
            finally:
                win.attributes("-topmost", True)
            if path:
                selected_audio["path"] = path
                audio_label.configure(text=path)

        ctk.CTkButton(body, text="选择 / 更换参考音频", command=choose_audio).pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(body, text="参考音频实际文本 *", font=("Microsoft YaHei", 12, "bold"), anchor="w").pack(fill="x", pady=(8, 4))
        prompt_box = ctk.CTkTextbox(body, height=110, wrap="word", font=("Microsoft YaHei", 12))
        prompt_box.pack(fill="x")
        prompt_text = os.getenv("GPT_SOVITS_PROMPT_TEXT", "").strip()
        if prompt_text:
            prompt_box.insert("1.0", prompt_text)
        else:
            prompt_box.insert("1.0", f"主人！{self.brain.state.name or '小宠'}终于见到你了，{self.brain.state.name or '小宠'}好想你！")

        ctk.CTkLabel(
            body,
            text="这里必须填参考音频里真实说出的文字。音频越干净、越少背景音乐、越接近你想要的语气，效果越好。",
            font=("Microsoft YaHei", 10),
            text_color="#7C8794",
            wraplength=540,
            justify="left",
        ).pack(fill="x", pady=(5, 10))

        options = ctk.CTkFrame(body, fg_color="transparent")
        options.pack(fill="x", pady=(6, 0))
        options.grid_columnconfigure(0, weight=1)
        options.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(options, text="语速 speed_factor", font=("Microsoft YaHei", 11, "bold"), anchor="w").grid(row=0, column=0, sticky="ew", padx=(0, 6))
        speed_entry = ctk.CTkEntry(options, height=34)
        speed_entry.insert(0, os.getenv("GPT_SOVITS_SPEED_FACTOR", "1.08"))
        speed_entry.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(3, 0))

        ctk.CTkLabel(options, text="语言", font=("Microsoft YaHei", 11, "bold"), anchor="w").grid(row=0, column=1, sticky="ew", padx=(6, 0))
        lang_entry = ctk.CTkEntry(options, height=34)
        lang_entry.insert(0, os.getenv("GPT_SOVITS_TEXT_LANG", "zh"))
        lang_entry.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))

        status = ctk.CTkLabel(body, text="", font=("Microsoft YaHei", 11), anchor="w", wraplength=540, justify="left")
        status.pack(fill="x", pady=(14, 0))

        footer = ctk.CTkFrame(win, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 18))
        for col in range(4):
            footer.grid_columnconfigure(col, weight=1, uniform="voice_footer")

        def save_voice() -> bool:
            path = selected_audio["path"].strip()
            prompt = prompt_box.get("1.0", "end").strip()
            api_url = api_entry.get().strip() or DEFAULT_GPT_SOVITS_API
            lang = lang_entry.get().strip() or "zh"
            speed = speed_entry.get().strip() or "1.08"
            if not path:
                status.configure(text="⚠️ 请先选择参考音频。", text_color="#F87171")
                return False
            if not prompt:
                status.configure(text="⚠️ 请填写参考音频实际说的文字。", text_color="#F87171")
                return False
            try:
                install_voice_profile(
                    source_audio_path=path,
                    prompt_text=prompt,
                    api_url=api_url,
                    prompt_lang=lang,
                    text_lang=lang,
                    speed_factor=speed,
                )
            except Exception as exc:
                status.configure(text=f"❌ 保存失败：{type(exc).__name__}: {exc}", text_color="#F87171")
                return False
            current_label.configure(text=current_voice_summary())
            status.configure(text="✅ 已保存为当前宠物声音。现在可以点击试听，或者直接开始语音交互。", text_color="#34D399")
            self._set_status("已切换到 GPT-SoVITS 自定义声音")
            return True

        def save_and_test() -> None:
            if save_voice():
                self._test_pet_voice()

        def use_edge() -> None:
            switch_to_edge_tts()
            current_label.configure(text=current_voice_summary())
            status.configure(text="已切换回 Edge TTS 兜底音色。", text_color="#A0AEC0")
            self._set_status("已切换回 Edge TTS")

        ctk.CTkButton(footer, text="保存声音", command=save_voice).grid(row=0, column=0, sticky="ew", padx=3)
        ctk.CTkButton(footer, text="保存并试听", command=save_and_test).grid(row=0, column=1, sticky="ew", padx=3)
        ctk.CTkButton(footer, text="改用 Edge 兜底", fg_color="#444444", hover_color="#555555", command=use_edge).grid(row=0, column=2, sticky="ew", padx=3)
        ctk.CTkButton(footer, text="关闭", fg_color="#444444", hover_color="#555555", command=win.destroy).grid(row=0, column=3, sticky="ew", padx=3)

    def _test_pet_voice(self) -> None:
        pet_name = self.brain.state.name or "小宠"
        sample = f"主人！{pet_name}换好新声音啦，快听听像不像你喜欢的感觉！"
        self._show_bubble(sample, auto_hide_ms=6500)
        self.pet_display.animate("talk")
        self.voice.speak(sample, cute=True)
        self._set_status(f"正在试听：{current_voice_summary()}")

    def _load_skill(self) -> None:
        # topmost 无边框窗口有时会挡住系统目录选择器，选择前临时取消置顶。
        try:
            self.attributes("-topmost", False)
            path = filedialog.askdirectory(parent=self, title="选择下载好的 skill 文件夹")
        finally:
            self.attributes("-topmost", True)
        if not path:
            return
        self._handle_skill_sources([Path(path)])

    def _handle_skill_sources(self, sources: list[Path]) -> None:
        installed: list[str] = []
        errors: list[str] = []

        for source in sources:
            try:
                installed.extend(self._install_skill_from_path(source))
            except Exception as exc:
                errors.append(f"{source.name}: {exc}")

        if installed:
            names = ", ".join(dict.fromkeys(installed))
            self._set_status(f"已添加 Skill：{names}")
            self._pet_says(f"Skill 添加好啦：{names}", animation="play")
        if errors:
            message = "；".join(errors)
            self._set_status("Skill 添加失败")
            self._show_bubble(f"Skill 添加失败：{message}", auto_hide_ms=8000)

    def _install_skill_from_path(self, source: Path) -> list[str]:
        source = source.expanduser().resolve()
        if not source.exists():
            raise FileNotFoundError("路径不存在")
        if not source.is_dir():
            raise ValueError("请拖入 skill 文件夹")
        if not self._looks_like_skill_dir(source):
            raise ValueError("文件夹中需要包含 skill.json 或 skill.py")

        target_root = DATA_DIR / "skills"
        target_root.mkdir(parents=True, exist_ok=True)
        target = target_root / source.name
        target_root_resolved = target_root.resolve()
        target_resolved = target.resolve()
        if source == target_resolved:
            return self._skill_names_for_target(self.brain.reload_skills(), target)
        if (target.is_symlink() or not target_resolved.is_relative_to(target_root_resolved)
                or target_root_resolved.is_relative_to(source)):
            raise RuntimeError("请选择独立的插件目录")
        with tempfile.TemporaryDirectory(dir=target_root.parent) as folder:
            stage, backup = Path(folder) / "new", Path(folder) / "old"
            shutil.copytree(source, stage)
            if target.exists():
                target.rename(backup)
            try:
                stage.rename(target)
                loaded = self._skill_names_for_target(self.brain.reload_skills(), target)
                if not loaded:
                    raise RuntimeError("插件加载失败，已恢复原来的版本")
                return loaded
            except Exception:
                if target.exists():
                    target.rename(Path(folder) / "rejected")
                if backup.exists():
                    backup.rename(target)
                self.brain.reload_skills()
                raise

    @staticmethod
    def _looks_like_skill_dir(path: Path) -> bool:
        return (path / "skill.json").exists() or (path / "skill.py").exists()

    @staticmethod
    def _skill_names_for_target(skills: list[dict[str, str]], target: Path) -> list[str]:
        target_paths = {target.resolve(), (target / "skill.py").resolve()}
        names: list[str] = []
        for skill in skills:
            try:
                skill_path = Path(skill["path"]).resolve()
            except Exception:
                continue
            if skill_path in target_paths:
                names.append(skill["name"])
        return names

    def _reload_skills(self) -> None:
        skills = self.brain.reload_skills()
        names = ", ".join(skill["name"] for skill in skills) or "无"
        self._pet_says(f"当前可用 skill：{names}", animation="talk")

    def _ask_pet_name(self) -> None:
        name = simpledialog.askstring("给它起名", "以后叫它什么？", parent=self)
        if name:
            self._on_user_message(f"以后你叫{name}")

    def _ask_owner_name(self) -> None:
        name = simpledialog.askstring("主人称呼", "你希望它怎么称呼你？", parent=self)
        if name:
            self._on_user_message(f"叫我{name}")

    def _refresh_display(self) -> None:
        self.pet_display.update_display(self.brain.state)
        if not self.voice.running:
            self._set_status(self.brain.get_status_text())

    def _show_bubble(self, text: str, auto_hide_ms: int = 5200) -> None:
        if self._bubble_after is not None:
            try:
                self.after_cancel(self._bubble_after)
            except Exception:
                pass
            self._bubble_after = None
        display_text = text.strip().replace("\n", " ")
        if len(display_text) > 70:
            display_text = display_text[:68] + "…"
        self.bubble_label.configure(text=display_text)
        if auto_hide_ms > 0:
            self._bubble_after = self.after(auto_hide_ms, lambda: self.bubble_label.configure(text=""))

    def _set_status(self, text: str) -> None:
        if hasattr(self, "status_label") and self.status_label.winfo_exists():
            self.status_label.configure(text=text[:58])

    def _schedule_tick(self) -> None:
        if not self._running:
            return
        self.brain.tick()
        self._refresh_display()
        self.after(self.POLL_MS, self._schedule_tick)

    def _start_drag(self, event) -> None:
        self._drag_start = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())
        self._drag_press = (event.x_root, event.y_root)
        self._drag_moved = False

    def _drag(self, event) -> None:
        dx = abs(event.x_root - self._drag_press[0])
        dy = abs(event.y_root - self._drag_press[1])
        if dx > 4 or dy > 4:
            self._drag_moved = True
        x = event.x_root - self._drag_start[0]
        y = event.y_root - self._drag_start[1]
        self.geometry(f"+{x}+{y}")

    def _maybe_pet_interaction(self, event) -> None:
        dx = abs(event.x_root - self._drag_press[0])
        dy = abs(event.y_root - self._drag_press[1])
        if not self._drag_moved and dx <= 4 and dy <= 4:
            self._action_pet()

    def _play_entrance_scene(self) -> None:
        frames = 28
        start_x = -self.window_width - 60
        target_x = self.window_target_x
        target_y = self.window_target_y

        def ease_out_cubic(t: float) -> float:
            return 1 - (1 - t) ** 3

        def step(i: int) -> None:
            if not self._running or not self.winfo_exists():
                return
            t = min(1.0, i / frames)
            eased = ease_out_cubic(t)
            x = int(start_x + (target_x - start_x) * eased)
            wobble = int(math.sin(i * 0.95) * 12 * (1 - t))
            y = target_y + wobble
            self.geometry(f"{self.window_width}x{self.window_height}+{x}+{y}")
            if i < frames:
                self.after(28, lambda: step(i + 1))
            else:
                self.pet_display.animate("entrance")
                self.after(280, self._say_startup_greeting)

        step(0)

    def _say_startup_greeting(self) -> None:
        pet_name = self.brain.state.name or "小宠"
        greeting = f"主人！{pet_name}终于见到你了，{pet_name}好想你！"
        self._show_bubble(greeting, auto_hide_ms=7200)
        self.pet_display.animate("talk")
        # 启动问候默认使用萌系 TTS；若 Edge TTS/网络不可用，会自动回退系统语音。
        self.voice.speak(greeting, cute=True)

    def _on_close(self) -> None:
        self._running = False
        self.voice.stop()
        self.brain.save()
        self.destroy()
