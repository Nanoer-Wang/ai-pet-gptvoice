"""Full app boot on a disposable desktop profile. Never speaks, records or uses the public internet."""
import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_first_launch_and_restart(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    shutil.copytree(repo / "src", tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    shutil.copyfile(repo / "run.py", tmp_path / "run.py")
    shutil.copyfile(__file__, tmp_path / "startup.py")
    env = dict(os.environ, OPENAI_API_KEY="", PYTHONUTF8="1")
    result = subprocess.run([sys.executable, "-B", "startup.py"], capture_output=True, text=True,
                            encoding="utf-8", timeout=45, env=env, cwd=tmp_path)
    print(result.stdout)
    assert result.returncode == 0, result.stderr


if __name__ == "__main__":
    import runpy
    import socket
    import customtkinter as ctk
    from src.ui import PetApp, config_dialog
    from src.voice import VoiceService
    from src.pet_graph import PetBrain

    def offline(*args):
        raise AssertionError("Network disabled")

    socket.socket.connect = offline
    VoiceService.speak = lambda *a, **kw: None
    widgets = []
    notes = []
    errors = []
    original_entry = config_dialog._make_labeled_entry
    original_button = ctk.CTkButton
    original_loop = ctk.CTk.mainloop

    def entry(*args, **kwargs):
        widget = original_entry(*args, **kwargs)
        widgets.append(widget)
        return widget

    class ObserveButton(original_button):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if kwargs.get("text") == "确定并启动":
                self.after(100, self.configure_test)

        def configure_test(self):
            widgets[0].insert(0, "offline-test")
            for i, value in [(1, "http://127.0.0.1:1/v1"), (3, "团子")]:
                widgets[i].delete(0, "end")
                widgets[i].insert(0, value)
            self.invoke()
            notes.append("config")

    def loop(win, *args, **kwargs):
        win.attributes("-alpha", 0)
        win.report_callback_exception = lambda kind, value, tb: errors.append(str(value))
        if isinstance(win, PetApp):
            def poll():
                if win.chat_panel._waiting:
                    win.after(40, poll)
                    return
                notes.append("reply")
                assert "我记住啦" in win.chat_panel.chat_display.get("1.0", "end")
                win._action_feed()
                win._open_voice_settings()
                dialogs = [x for x in win.winfo_children() if isinstance(x, ctk.CTkToplevel)]
                assert len(dialogs) == 2
                for dialog in dialogs:
                    dialog.attributes("-alpha", 0)
                notes.append("settings")
                win.after(100, win._on_close)

            def send():
                win._open_chat()
                win.chat_window.attributes("-alpha", 0)
                win.chat_panel.input_entry.insert(0, "我叫小青")
                win.chat_panel.send_btn.invoke()
                notes.append("send")
                win.after(50, poll)

            win.after(1600, send)
        win.after(9000, win.destroy)
        original_loop(win, *args, **kwargs)

    config_dialog._make_labeled_entry = entry
    ctk.CTkButton = ObserveButton
    ctk.CTk.mainloop = loop
    runpy.run_path("run.py", run_name="__main__")
    print("events", notes, "errors", errors)
    assert notes == ["config", "send", "reply", "settings"] and not errors
    pet = PetBrain().state
    assert (pet.name, pet.owner_name) == ("团子", "小青")
    assert pet.hunger > 75
