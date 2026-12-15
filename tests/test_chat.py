"""Real LangGraph and SDK requests against a loopback-only test endpoint."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from src.config import config
from src.pet_graph import PetBrain
from src.skill_loader import SkillManager
from src import skill_loader


@pytest.fixture
def endpoint():
    requests = []
    replies = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            request["_path"] = self.path
            requests.append(request)
            reply = replies.pop(0) if replies else {"content": "收到"}
            reason = "tool_calls" if "tool_calls" in reply else "stop"
            payload = json.dumps({
                "id": "chatcmpl-test", "object": "chat.completion", "created": 1700000000,
                "model": "deepseek-test",
                "choices": [{"index": 0, "finish_reason": reason,
                             "message": {"role": "assistant", **reply}}]
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        config.llm.api_base = f"http://127.0.0.1:{server.server_port}/v1"
        thread = threading.Thread(target=server.serve_forever, args=(0.03,), daemon=True)
        thread.start()
        try:
            yield requests, replies
        finally:
            server.shutdown()
            thread.join(2)


@pytest.mark.parametrize("thinking", [False, True])
def test_single_input_per_turn(brain, endpoint, thinking):
    received, _ = endpoint
    brain.set_reasoning_mode(thinking)
    assert brain.chat("在吗") == "收到"
    assert len(received) == 1
    assert [m["role"] for m in received[0]["messages"]] == ["system", "user"]


@pytest.mark.parametrize("thinking", [False, True])
def test_tool_roundtrip(brain, endpoint, thinking):
    received, replies = endpoint
    brain.set_reasoning_mode(thinking)
    replies.append({"content": "", "reasoning_content": "test-marker",
                    "tool_calls": [{"id": "call_1", "type": "function",
                                    "function": {"name": "save_memory",
                                                 "arguments": json.dumps({"content": "偏爱蓝色"})}}]})
    assert brain.chat("记住我的偏好") == "收到"
    assert len(received) == 2
    assert received[0]["thinking"]["type"] == ("enabled" if thinking else "disabled")
    messages = received[1]["messages"]
    assert messages[-1]["role"] == "tool" and messages[-1]["tool_call_id"] == "call_1"
    if thinking:
        assert messages[-2]["reasoning_content"] == "test-marker"
    restored = PetBrain().state
    assert [m.content for m in restored.long_term_memories] == ["偏爱蓝色"]
    assert [m["content"] for m in restored.conversation_history] == ["记住我的偏好", "收到"]


def test_example_skill():
    folder = Path(skill_loader.__file__).parents[1] / "examples" / "skills"
    manager = SkillManager([folder])
    assert manager.run_skill("echo", "你好", {"pet_name": "团子"}) == "团子 通过 echo skill 收到：你好"
    assert "未找到" in manager.run_skill("missing", "")


def test_handler_internal_typeerror_not_retried():
    calls = []

    class Demo:
        @staticmethod
        def run(query, context=None):
            calls.append(query)
            raise TypeError("handler failed")

    with pytest.raises(TypeError):
        SkillManager._handler_from_module(Demo)("test", {})
    assert calls == ["test"]


def test_failed_upgrade_preserves_previous_skill(brain, tmp_path, monkeypatch):
    from src.ui import app
    from types import SimpleNamespace
    from shutil import copytree
    monkeypatch.setattr(app, "DATA_DIR", tmp_path / "data")
    target = app.DATA_DIR / "skills" / "echo_skill"
    copytree(Path(skill_loader.__file__).parents[1] / "examples" / "skills" / "echo_skill", target)
    brain.reload_skills()
    assert "echo" in brain.skill_manager.skills
    broken = tmp_path / "echo_skill"
    broken.mkdir()
    (broken / "skill.json").write_text("{", encoding="utf-8")
    ui = SimpleNamespace(brain=brain, _looks_like_skill_dir=app.PetApp._looks_like_skill_dir,
                         _skill_names_for_target=app.PetApp._skill_names_for_target)
    with pytest.raises(RuntimeError):
        app.PetApp._install_skill_from_path(ui, broken)
    assert (target / "skill.py").is_file() and "echo" in brain.skill_manager.skills


@pytest.mark.parametrize("thinking", [False, True])
def test_deepseek_request_path(brain, endpoint, thinking):
    received, _ = endpoint
    config.llm.api_base = config.llm.api_base.removesuffix("/v1")
    config.llm.model_name = "deepseek-flash"
    brain.set_reasoning_mode(thinking)
    assert brain.chat("在吗") == "收到"
    req, = received
    assert req["_path"] == "/chat/completions"
    assert req["model"] == "deepseek-flash"
    assert req["thinking"]["type"] == ("enabled" if thinking else "disabled")
    if thinking:
        assert req["reasoning_effort"] == "high"
