from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from src.models.pet_state import PetMood


MOOD_LABEL = {
    PetMood.HAPPY: "开心",
    PetMood.NEUTRAL: "平静",
    PetMood.SAD: "难过",
    PetMood.HUNGRY: "饿了",
    PetMood.SLEEPY: "困了",
    PetMood.EXCITED: "兴奋",
    PetMood.ANGRY: "生气",
    PetMood.SHY: "怕生",
}


class PetDisplay(ctk.CTkFrame):
    """桌面宠物显示组件。

    不再依赖 emoji 字体，而是用 Canvas 绘制一个稳定可动画的小宠物。
    支持轻微待机抖动、摸头、玩耍、说话、吃饭等动作，体验更接近 QQ 宠物。
    """

    def __init__(self, master, pet_name: str = "未命名", compact: bool = False, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.compact = compact
        self._mood: PetMood = PetMood.SHY
        self._anim_after: str | None = None
        self._idle_after: str | None = None
        self._anim_dx = 0
        self._anim_dy = 0
        self._pose = "idle"
        self._pose_frame = 0

        self.canvas_width = 172 if compact else 220
        self.canvas_height = 138 if compact else 172
        self.canvas = tk.Canvas(
            self,
            width=self.canvas_width,
            height=self.canvas_height,
            highlightthickness=0,
            bd=0,
            bg="#101827",
            cursor="hand2",
        )
        self.canvas.pack(pady=(4, 0))

        self.name_label = ctk.CTkLabel(self, text=pet_name, font=("Microsoft YaHei", 15, "bold"))
        self.name_label.pack(pady=(2, 0))

        self.mood_label = ctk.CTkLabel(self, text="怕生", font=("Microsoft YaHei", 11), text_color="#9AA6B2")
        self.mood_label.pack(pady=(0, 2))

        self.relation_label = ctk.CTkLabel(self, text="陌生 0", font=("Microsoft YaHei", 10), text_color="#9AA6B2")
        self.relation_label.pack(pady=(0, 6))

        self._draw_pet(PetMood.SHY)
        self.after(1200, self._idle_loop)

    def enable_drag(self, start_callback, drag_callback, release_callback=None) -> None:
        """让宠物区域既能拖动窗口，也能在轻点时触发互动。"""
        for widget in (self, self.canvas, self.name_label, self.mood_label, self.relation_label):
            widget.bind("<ButtonPress-1>", start_callback)
            widget.bind("<B1-Motion>", drag_callback)
            if release_callback is not None:
                widget.bind("<ButtonRelease-1>", release_callback)

    def update_display(self, pet_state) -> None:
        mood = pet_state.mood if isinstance(pet_state.mood, PetMood) else PetMood(pet_state.mood)
        self._mood = mood
        self._draw_pet(mood)
        self.name_label.configure(text=pet_state.display_name)
        self.mood_label.configure(text=MOOD_LABEL.get(mood, "未知"))
        self.relation_label.configure(text=f"{pet_state.relationship_label} · 亲密 {pet_state.intimacy:.0f}")

    def animate(self, kind: str = "bounce", on_done: Callable[[], None] | None = None) -> None:
        """播放一个短动作动画。"""
        if self._anim_after is not None:
            try:
                self.after_cancel(self._anim_after)
            except Exception:
                pass
            self._anim_after = None

        patterns: dict[str, list[tuple[int, int, str]]] = {
            "idle": [(0, 0, "idle"), (0, -3, "idle"), (0, 0, "idle"), (0, 2, "idle"), (0, 0, "idle")],
            "entrance": [(-7, 3, "stagger"), (6, -4, "stagger"), (-5, 3, "stagger"), (4, -3, "stagger"), (0, 0, "happy")],
            "stagger": [(-8, 3, "stagger"), (7, -3, "stagger"), (-5, 2, "stagger"), (5, -2, "stagger"), (0, 0, "idle")],
            "talk": [(0, 0, "talk"), (0, -2, "talk"), (0, 0, "talk"), (0, -2, "talk"), (0, 0, "idle")],
            "pet": [(0, -6, "pet"), (0, -9, "pet"), (0, -4, "pet"), (0, 0, "happy")],
            "play": [(-6, -5, "play"), (6, -8, "play"), (-4, -5, "play"), (4, -7, "play"), (0, 0, "happy")],
            "eat": [(0, 2, "eat"), (0, 0, "eat"), (0, 2, "eat"), (0, 0, "happy")],
            "sleep": [(0, 1, "sleep"), (0, 2, "sleep"), (0, 1, "sleep"), (0, 0, "sleep")],
            "angry": [(-4, 0, "angry"), (4, 0, "angry"), (-3, 0, "angry"), (3, 0, "angry"), (0, 0, "idle")],
        }
        frames = patterns.get(kind, patterns["idle"])

        def step(index: int) -> None:
            if not self.winfo_exists():
                return
            if index >= len(frames):
                self._anim_dx = 0
                self._anim_dy = 0
                self._pose = "idle"
                self._pose_frame = 0
                self._draw_pet(self._mood)
                if on_done:
                    on_done()
                return
            self._anim_dx, self._anim_dy, self._pose = frames[index]
            self._pose_frame = index
            self._draw_pet(self._mood)
            self._anim_after = self.after(90, lambda: step(index + 1))

        step(0)

    def _idle_loop(self) -> None:
        if not self.winfo_exists():
            return
        if self._pose == "idle":
            self.animate("idle")
        self._idle_after = self.after(4200, self._idle_loop)

    def _draw_pet(self, mood: PetMood) -> None:
        c = self.canvas
        c.delete("all")
        w, h = self.canvas_width, self.canvas_height
        dx, dy = self._anim_dx, self._anim_dy
        pose = self._pose

        # 背景光晕和脚下阴影
        c.create_oval(18, 15, w - 18, h - 7, fill="#172033", outline="")
        c.create_oval(35, 28, w - 35, h - 18, fill="#22304a", outline="")
        c.create_oval(w * 0.27, h - 22, w * 0.73, h - 6, fill="#0b1220", outline="")

        body_color = "#f7bed5"
        belly_color = "#ffe2eb"
        ear_color = "#ff9fc5"
        cheek_color = "#ff83aa"
        accent = "#f472b6"
        if mood == PetMood.HUNGRY or pose == "eat":
            body_color, belly_color, ear_color, accent = "#f8d77f", "#fff1b8", "#f0bd59", "#d97706"
        elif mood == PetMood.SLEEPY or pose == "sleep":
            body_color, belly_color, ear_color, accent = "#b9c7ff", "#dce5ff", "#9aacef", "#818cf8"
        elif mood == PetMood.ANGRY or pose == "angry":
            body_color, belly_color, ear_color, accent = "#ff9d9d", "#ffd5d5", "#f07676", "#ef4444"
        elif mood == PetMood.EXCITED or pose in {"play", "happy", "pet"}:
            body_color, belly_color, ear_color, accent = "#a8f0cf", "#d9ffec", "#72dca9", "#10b981"
        elif mood == PetMood.SAD:
            body_color, belly_color, ear_color, accent = "#a9d8ff", "#d8efff", "#78bde8", "#60a5fa"

        tag = "pet"
        xmid = w * 0.5
        top = 24
        body_left, body_top, body_right, body_bottom = w * 0.22, 36, w * 0.78, h - 14

        # 耳朵：用略夸张的软塌感，接近萌宠/梗图质感。
        ear_wobble = 4 if pose in {"stagger", "play"} and self._pose_frame % 2 == 0 else -2
        c.create_polygon(w * 0.31, 50, w * 0.38 + ear_wobble, 12, w * 0.48, 52, fill=ear_color, outline="#fff7fb", width=2, tags=tag)
        c.create_polygon(w * 0.69, 50, w * 0.62 - ear_wobble, 12, w * 0.52, 52, fill=ear_color, outline="#fff7fb", width=2, tags=tag)
        c.create_polygon(w * 0.35, 45, w * 0.39 + ear_wobble, 24, w * 0.44, 50, fill="#ffd7e6", outline="", tags=tag)
        c.create_polygon(w * 0.65, 45, w * 0.61 - ear_wobble, 24, w * 0.56, 50, fill="#ffd7e6", outline="", tags=tag)

        # 身体、肚皮、尾巴
        c.create_oval(body_left, body_top, body_right, body_bottom, fill=body_color, outline="#fff7fb", width=2, tags=tag)
        c.create_oval(w * 0.38, 75, w * 0.62, h - 22, fill=belly_color, outline="", tags=tag)
        c.create_oval(w * 0.71, h * 0.58, w * 0.83, h * 0.72, fill=body_color, outline="#fff7fb", width=1, tags=tag)

        # 小脚和小手
        leg_shift = 4 if pose in {"stagger", "play"} and self._pose_frame % 2 == 0 else 0
        c.create_oval(w * 0.25 + leg_shift, h - 34, w * 0.40 + leg_shift, h - 12, fill=body_color, outline="#fff7fb", width=1, tags=tag)
        c.create_oval(w * 0.60 - leg_shift, h - 34, w * 0.75 - leg_shift, h - 12, fill=body_color, outline="#fff7fb", width=1, tags=tag)
        c.create_oval(w * 0.16, 82, w * 0.34, 100, fill=body_color, outline="#fff7fb", width=1, tags=tag)
        c.create_oval(w * 0.66, 82, w * 0.84, 100, fill=body_color, outline="#fff7fb", width=1, tags=tag)

        # 眼睛和表情
        eye_y = 65
        if mood == PetMood.SLEEPY or pose == "sleep":
            c.create_arc(w * 0.35, eye_y - 4, w * 0.46, eye_y + 8, start=0, extent=180, style="arc", outline="#1f2937", width=2, tags=tag)
            c.create_arc(w * 0.54, eye_y - 4, w * 0.65, eye_y + 8, start=0, extent=180, style="arc", outline="#1f2937", width=2, tags=tag)
            c.create_text(w * 0.77, 34, text="Zz", fill="#dbeafe", font=("Microsoft YaHei", 12, "bold"), tags=tag)
        elif mood == PetMood.EXCITED or pose in {"play", "happy"}:
            c.create_text(w * 0.41, eye_y, text="★", fill="#111827", font=("Microsoft YaHei", 15, "bold"), tags=tag)
            c.create_text(w * 0.59, eye_y, text="★", fill="#111827", font=("Microsoft YaHei", 15, "bold"), tags=tag)
        else:
            c.create_oval(w * 0.36, eye_y - 7, w * 0.45, eye_y + 6, fill="#111827", outline="", tags=tag)
            c.create_oval(w * 0.55, eye_y - 7, w * 0.64, eye_y + 6, fill="#111827", outline="", tags=tag)
            c.create_oval(w * 0.393, eye_y - 5, w * 0.419, eye_y - 2, fill="#ffffff", outline="", tags=tag)
            c.create_oval(w * 0.583, eye_y - 5, w * 0.609, eye_y - 2, fill="#ffffff", outline="", tags=tag)

        c.create_oval(w * 0.29, 78, w * 0.40, 88, fill=cheek_color, outline="", tags=tag)
        c.create_oval(w * 0.60, 78, w * 0.71, 88, fill=cheek_color, outline="", tags=tag)

        if mood == PetMood.SAD:
            c.create_arc(w * 0.45, 84, w * 0.55, 96, start=20, extent=140, style="arc", outline="#111827", width=2, tags=tag)
            c.create_line(w * 0.65, 70, w * 0.67, 82, fill="#60a5fa", width=2, tags=tag)
        elif mood == PetMood.ANGRY or pose == "angry":
            c.create_line(w * 0.35, 58, w * 0.45, 63, fill="#111827", width=2, tags=tag)
            c.create_line(w * 0.65, 58, w * 0.55, 63, fill="#111827", width=2, tags=tag)
            c.create_line(w * 0.46, 90, w * 0.54, 90, fill="#111827", width=2, tags=tag)
            c.create_text(w * 0.74, 52, text="!", fill=accent, font=("Microsoft YaHei", 14, "bold"), tags=tag)
        elif mood == PetMood.HUNGRY or pose == "eat":
            c.create_oval(w * 0.47, 84, w * 0.53, 93, fill="#111827", outline="", tags=tag)
            c.create_text(w * 0.75, 82, text="饭?", fill="#78350f", font=("Microsoft YaHei", 10, "bold"), tags=tag)
        elif pose == "talk":
            c.create_oval(w * 0.46, 84, w * 0.54, 96, fill="#111827", outline="", tags=tag)
            c.create_arc(w * 0.46, 82, w * 0.54, 96, start=200, extent=140, style="arc", outline="#ffffff", width=1, tags=tag)
        elif pose == "pet":
            c.create_arc(w * 0.44, 82, w * 0.56, 99, start=200, extent=140, style="arc", outline="#111827", width=2, tags=tag)
            c.create_text(w * 0.73, 43, text="♥", fill="#fb7185", font=("Microsoft YaHei", 15, "bold"), tags=tag)
            c.create_text(w * 0.27, 46, text="♥", fill="#fb7185", font=("Microsoft YaHei", 12, "bold"), tags=tag)
        else:
            c.create_arc(w * 0.44, 80, w * 0.56, 98, start=200, extent=140, style="arc", outline="#111827", width=2, tags=tag)

        # 小高光和装饰符号
        c.create_oval(w * 0.33, 44, w * 0.43, 52, fill="#ffffff", outline="", tags=tag)
        if pose in {"stagger", "entrance"}:
            c.create_line(w * 0.17, 48, w * 0.09, 42, fill="#93c5fd", width=2, tags=tag)
            c.create_line(w * 0.83, 48, w * 0.91, 42, fill="#93c5fd", width=2, tags=tag)
        if pose == "play":
            c.create_text(w * 0.23, 31, text="✦", fill="#fde68a", font=("Microsoft YaHei", 14, "bold"), tags=tag)
            c.create_text(w * 0.78, 33, text="✦", fill="#fde68a", font=("Microsoft YaHei", 14, "bold"), tags=tag)

        c.move(tag, dx, dy)
