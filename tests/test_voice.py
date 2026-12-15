import os
import subprocess
from unittest.mock import MagicMock

import speech_recognition as sr
from dotenv import dotenv_values
from src import voice_profile, wsl_bridge
from src.voice import VoiceService


def test_voice_fallback_order(monkeypatch):
    v = VoiceService(lambda _: None)
    monkeypatch.setenv("VOICE_TTS_ENGINE", "gpt_sovits")
    events = []

    def fail(name):
        def call(*args, **kwargs):
            events.append(name)
            raise RuntimeError("offline")
        return call

    monkeypatch.setattr(v, "_speak_with_gpt_sovits", fail("gpt"))
    monkeypatch.setattr(v, "_speak_with_edge_tts", fail("edge"))
    monkeypatch.setattr(v, "_speak_with_pyttsx3", lambda *a, **kw: events.append("system"))
    v._speak_sync("你好", on_done=lambda: events.append("done"))
    assert events == ["gpt", "edge", "system", "done"]


def test_multiline_voice_profile(tmp_path):
    source = tmp_path / "sample.wav"
    source.write_bytes(b"test-copy-only")
    prompt = "你好，\n今天过得怎么样？"
    voice_profile.install_voice_profile(source, prompt)
    loaded = dotenv_values(voice_profile.get_env_path())
    assert loaded["GPT_SOVITS_PROMPT_TEXT"] == prompt


def test_voice_settings_keep_api_key(tmp_path):
    source = tmp_path / "sample.wav"
    source.write_bytes(b"test-copy-only")
    path = voice_profile.get_env_path()
    path.write_text("OPENAI_API_KEY=qa\n", encoding="utf-8")
    voice_profile.install_voice_profile(source, "测试", api_url="http://127.0.0.1:9880/")
    assert os.environ["GPT_SOVITS_API"] == "http://127.0.0.1:9880/tts"
    assert voice_profile.switch_to_edge_tts()["OPENAI_API_KEY"] == "qa"


def test_preview_pauses_running_mic(monkeypatch):
    v = VoiceService(lambda _: None)
    v._running = True
    paused = []
    monkeypatch.setenv("VOICE_TTS_ENGINE", "edge")
    monkeypatch.setattr(v, "_speak_with_edge_tts", lambda *a, **kw: paused.append(v.paused))
    v._speak_sync("试听")
    assert paused == [True] and not v.paused


def test_stop_while_recognizing(monkeypatch):
    delivered = []
    v = VoiceService(delivered.append)
    v._running = True
    monkeypatch.setattr(sr, "Recognizer", MagicMock())
    monkeypatch.setattr(sr, "Microphone", MagicMock())

    def late(*args):
        v.stop()
        return "延迟的结果"

    monkeypatch.setattr(v, "_recognize", late)
    v._listen_loop()
    assert delivered == []


def test_no_mic_recovery(monkeypatch):
    states = []
    v = VoiceService(lambda _: None, on_state_change=states.append)
    monkeypatch.setattr(sr, "Microphone", MagicMock(side_effect=OSError()))
    v.start()
    v._thread.join(3)
    assert states == [True, False] and not v.running


def test_wsl_missing(monkeypatch):
    monkeypatch.setattr(wsl_bridge, "has_wsl", lambda: False)
    assert not wsl_bridge.run_wsl_command("pwd").ok


def test_wsl_timeout(monkeypatch):
    monkeypatch.setattr(wsl_bridge, "has_wsl", lambda: True)
    monkeypatch.setattr(subprocess, "run", MagicMock(side_effect=subprocess.TimeoutExpired("pwd", 5)))
    error = wsl_bridge.run_wsl_command("pwd", timeout_sec=5).stderr
    assert "超时" in error or "超过" in error


def test_wsl_decode_gbk():
    assert wsl_bridge.decode_bytes("目录".encode("gbk")) == "目录"


def test_wsl_decode_utf16():
    assert wsl_bridge.decode_bytes("Ubuntu\r\n".encode("utf-16-le")) == "Ubuntu"
