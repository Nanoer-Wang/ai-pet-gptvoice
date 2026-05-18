from __future__ import annotations

import customtkinter as ctk


class ChatPanel(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.chat_display = ctk.CTkTextbox(self, wrap="word", state="disabled", font=("Microsoft YaHei", 13))
        self.chat_display.pack(fill="both", expand=True, padx=8, pady=(8, 4))

        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x", padx=8, pady=(0, 8))

        self.input_entry = ctk.CTkEntry(input_frame, placeholder_text="和小宠物说话...", font=("Microsoft YaHei", 13))
        self.input_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.input_entry.bind("<Return>", lambda _event: self._on_send())

        self.send_btn = ctk.CTkButton(input_frame, text="发送", width=64, command=self._on_send)
        self.send_btn.pack(side="right")

        self.on_send_callback = None
        self._waiting = False
        self._pet_name = "小宠物"

    def _on_send(self) -> None:
        text = self.input_entry.get().strip()
        if not text or self._waiting:
            return
        self.input_entry.delete(0, "end")
        if self.on_send_callback:
            self._waiting = True
            self.send_btn.configure(state="disabled", text="...")
            self.on_send_callback(text)

    def on_response_ready(self) -> None:
        self._waiting = False
        self.send_btn.configure(state="normal", text="发送")
        self.input_entry.focus()

    def add_message(self, role: str, content: str) -> None:
        self.chat_display.configure(state="normal")
        if role == "user":
            prefix = "你"
            tag = "user"
            color = "#4A90D9"
        else:
            prefix = self._pet_name
            tag = "pet"
            color = "#2ECC71"
        self.chat_display.insert("end", f"{prefix}: ", tag)
        self.chat_display.insert("end", f"{content}\n\n")
        self.chat_display.tag_config(tag, foreground=color)
        self.chat_display.configure(state="disabled")
        self.chat_display.see("end")

    def set_pet_name(self, name: str) -> None:
        self._pet_name = name or "小宠物"
