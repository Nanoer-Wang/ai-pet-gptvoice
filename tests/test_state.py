import datetime
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from src import config as cfg, pet_graph
from src.memory_policy import save_memory_with_policy
from src.models.pet_state import PetState
from src.pet_agent import AgentResult, PetAgent, build_system_prompt
from src.pet_graph import PetBrain


def test_profile_confirm_restart(brain):
    brain.chat("我叫阿青")
    brain.chat("我叫小蓝")
    again = PetBrain()
    assert again.state.owner_name == "阿青"
    again.chat("确认更新")
    assert PetBrain().state.owner_name == "小蓝"
    assert [m.content for m in again.store.get_important_memories()] == ["主人的名字/称呼是 小蓝"]


def test_profile_reject(brain):
    for text in ("以后你叫团子", "你叫球球", "不更新"):
        brain.chat(text)
    assert PetBrain().state.name == "团子"
    assert not brain.state.pending_memory_update


def test_negative_confirmation(brain):
    for text in ("我叫小白", "我叫小黑", "不要改成小黑"):
        brain.chat(text)
    assert PetBrain().state.owner_name == "小白"


@pytest.mark.parametrize("text", ["你叫什么名字？", "我是来聊天的", "明天叫我起床"])
def test_non_naming_input(brain, monkeypatch, text):
    monkeypatch.setattr(PetAgent, "chat", lambda *args: AgentResult("ok"))
    brain.chat(text)
    assert (brain.state.name, brain.state.owner_name) == ("", "")


def test_memory_dedup_and_bounds(brain):
    state = brain.state
    assert save_memory_with_policy(state, "喜欢蓝色。", 2).memories[0].importance == 1
    assert not save_memory_with_policy(state, "喜欢蓝色").memories
    for i in range(50):
        state.add_short_memory(str(i))
    assert len(state.short_term_memories) == 20
    assert PetState.from_json(state.to_json()) == state


def test_actions_and_restart(brain):
    for _ in range(10):
        brain.feed()
        brain.play()
        brain.sleep()
    restored = PetBrain().state
    assert (restored.hunger, restored.energy, restored.happiness) == (90, 100, 100)
    assert (restored.level, restored.experience) == (2, 30)


def test_poll_clock(brain, monkeypatch):
    # Inject a clock only into pet_graph. No elapsed real time or sleep required.
    start = brain.last_tick
    clock = iter(start + datetime.timedelta(seconds=i * 3) for i in range(1, 101))
    monkeypatch.setattr(pet_graph, "dt", SimpleNamespace(datetime=SimpleNamespace(now=lambda: next(clock))))
    before = brain.state.hunger
    for _ in range(100):
        brain.tick()
    assert before - brain.state.hunger == pytest.approx(0.5)


def test_chat_not_elapsed_time(brain):
    before = brain.state.hunger
    for _ in range(5):
        brain.chat("叫我小明")
    assert brain.state.hunger == pytest.approx(before)


def test_blank_turn_no_duplicate(brain):
    brain.chat("我叫小米")
    saved = brain.store.get_chat_history()
    brain.chat("   ")
    assert brain.store.get_chat_history() == saved


def test_clear_survives_restart(brain):
    brain.chat("我叫小米")
    brain.store.clear_chat_history()
    assert PetBrain().state.conversation_history == []


def test_short_memory_recency(brain):
    for i in range(10):
        brain.state.add_short_memory(f"条目{i}")
    prompt = build_system_prompt(brain.state, brain.skill_manager)
    assert "条目9" in prompt and "条目0" not in prompt


def test_memory_archive_dedup_on_restart(brain):
    for i in range(41):
        brain.store.save_memory(brain.state.add_long_memory(f"测试记忆{i}", 0.5 + i / 100))
    brain.save()
    again = PetBrain()
    assert not save_memory_with_policy(again.state, "测试记忆0").memories


def test_chat_failure_rollback(brain, monkeypatch):
    def broken(self, text, state):
        raise TimeoutError("simulated timeout")

    monkeypatch.setattr(PetAgent, "chat", broken)
    with pytest.raises(TimeoutError):
        brain.chat("测试超时")
    brain.save()
    assert PetBrain().state.conversation_history == []


def test_db_failure_atomic(brain, monkeypatch):
    def broken(*args):
        raise OSError("simulated write failure")

    monkeypatch.setattr(pet_graph.PetMemoryStore, "save_memory", broken)
    with pytest.raises(OSError):
        brain.chat("我叫阿青")
    assert not PetBrain().state.owner_name


def test_concurrent_history_pairs(brain, monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def chat(self, text, state):
        if text == "甲":
            entered.set()
            assert release.wait(8)
        return AgentResult("回复" + text)

    monkeypatch.setattr(PetAgent, "chat", chat)
    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(brain.chat, "甲")
        assert entered.wait(5)
        b = pool.submit(brain.chat, "乙")
        try:
            b.result(timeout=2)
        except TimeoutError:
            pass  # serialized implementations can safely wait behind A
        finally:
            release.set()
        a.result(timeout=5)
        b.result(timeout=5)
    rows = PetBrain().state.conversation_history
    print("persisted pairs", [(x["role"], x["content"]) for x in rows])
    assert [(x["role"], x["content"]) for x in rows] == [
        ("user", "甲"), ("assistant", "回复甲"), ("user", "乙"), ("assistant", "回复乙")
    ]


def test_template_does_not_erase_external_key(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-xxx\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test")
    llm = cfg.LLMConfig()
    llm.load_from_env()
    assert llm.api_key == "offline-test"


def test_placeholder_rejected():
    assert not cfg.LLMConfig(api_key="sk-xxx").is_valid
