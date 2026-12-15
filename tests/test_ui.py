"""Exercise real Tk widgets with audio muted. A desktop session is required."""
import pytest
from src.ui import app, config_dialog
from src.voice import VoiceService
from src import config as cfg


@pytest.fixture(scope="module")
def window(tmp_path_factory):
    from src import skill_loader
    with pytest.MonkeyPatch.context() as patch:
        root = tmp_path_factory.mktemp("gui")
        data = root / "data"
        patch.chdir(root)
        patch.setattr(cfg.config, "pet", cfg.PetConfig(save_dir=data))
        patch.setattr(skill_loader, "DATA_DIR", data)
        patch.setattr(app, "DATA_DIR", data)
        patch.setattr(VoiceService, "speak", lambda *args, **kwargs: None)
        patch.setattr(app.PetApp, "_play_entrance_scene", lambda self: None)
        win = app.PetApp()
        win.attributes("-alpha", 0)
        win.update()
        try:
            yield win
        finally:
            win._on_close()


def test_config_roundtrip(tmp_path, monkeypatch):
    path = tmp_path / "data" / ".env"
    monkeypatch.setattr(config_dialog, "_get_env_path", lambda: path)
    config_dialog.save_env("offline-key", "http://127.0.0.1:1/v1", "qa", "团子")
    loaded = cfg.AppConfig()
    assert loaded.llm.is_valid and loaded.pet.name == "团子"


def test_controls_reachable(window):
    window.update()
    widgets = [window.voice_btn, window.voice_profile_btn, window.reasoning_btn, window.status_label]
    sizes = [(w.cget("text")[:8], w.winfo_ismapped(), w.winfo_height(), w.winfo_reqheight()) for w in widgets]
    print("window", window.winfo_geometry(), "requested height", window.main.winfo_reqheight(), sizes)
    assert all(mapped and height >= required - 1 for _, mapped, height, required in sizes), sizes


def test_open_panel_and_actions(window):
    window._open_chat()
    window.chat_window.attributes("-alpha", 0)
    window.update()
    assert window.chat_panel.winfo_exists()
    for action in (window._action_feed, window._action_play, window._action_sleep, window._action_pet):
        action()
    assert window.brain.state.intimacy > 0


def test_reasoning_color_reset(window):
    original = window.reasoning_btn.cget("fg_color")
    window._toggle_reasoning_mode()
    assert window.brain.reasoning_mode
    window._toggle_reasoning_mode()
    assert not window.brain.reasoning_mode
    assert window.reasoning_btn.cget("fg_color") == original


def test_reply_after_close(window):
    window._open_chat()
    window.chat_window.attributes("-alpha", 0)
    window.update()
    window.chat_window.destroy()
    window._on_reply("延迟回复")
    assert window.bubble_label.cget("text") == "延迟回复"
