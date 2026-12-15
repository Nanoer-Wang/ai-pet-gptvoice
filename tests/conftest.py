"""Run only the source in a temporary copy, never the repository's data or local plugins."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
temp = tempfile.TemporaryDirectory(prefix="pet-qa-")
work = Path(temp.name)
shutil.copytree(REPO / "src", work / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
shutil.copytree(REPO / "examples", work / "examples")
sys.path.insert(0, str(work))
sys.dont_write_bytecode = True
for key in list(os.environ):
    if key.startswith(("PET_", "OPENAI_", "DEEPSEEK_", "LANGCHAIN_", "LANGSMITH_", "VOICE_", "GPT_SOVITS_", "LLM_")):
        del os.environ[key]
os.environ.update(OPENAI_API_KEY="offline-test", OPENAI_API_BASE="http://127.0.0.1:1/v1",
                  LLM_MODEL_NAME="deepseek-test", NO_PROXY="127.0.0.1,localhost")
from src import config as cfg, skill_loader, voice_profile
from src.pet_graph import PetBrain

assert cfg.ROOT_DIR == work


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    import socket
    connect = socket.socket.connect

    def loopback_only(sock, addr):
        if not isinstance(addr, tuple) or addr[0] != "127.0.0.1":
            raise AssertionError("External network disabled")
        return connect(sock, addr)

    monkeypatch.setattr(socket.socket, "connect", loopback_only)
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(cfg, "DATA_DIR", data)
    monkeypatch.setattr(cfg, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(skill_loader, "DATA_DIR", data)
    monkeypatch.setattr(voice_profile, "get_data_dir", lambda: data)
    monkeypatch.setattr(cfg.config, "pet", cfg.PetConfig(save_dir=data))
    monkeypatch.setattr(cfg.config, "llm", cfg.LLMConfig(api_key="test", api_base="http://127.0.0.1:1/v1"))
    env = os.environ.copy()
    yield
    os.environ.clear()
    os.environ.update(env)


@pytest.fixture
def brain():
    return PetBrain()
