from __future__ import annotations

import datetime as dt
from datetime import timedelta
import threading
from copy import deepcopy
from functools import wraps
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.config import config
from src.memory_policy import (
    MemoryWriteResult,
    apply_pending_memory_update,
    extract_owner_name,
    extract_pet_name,
    pending_confirmation_intent,
    pending_memory_prompt,
    reject_pending_memory_update,
    save_owner_name_with_policy,
    save_memory_with_policy,
    save_pet_name_with_policy,
)
from src.memory import PetMemoryStore
from src.models.pet_state import Memory, PetActivity, PetState
from src.pet_agent import PetAgent
from src.skill_loader import SkillManager


class GraphState(TypedDict):
    pet: PetState
    user_input: str
    response: str
    new_memories: list[Memory]
    retired_memory_ids: list[int]
    reasoning_mode: bool
    skill_manager: SkillManager
    store: PetMemoryStore


def idle_node(state: GraphState) -> dict:
    pet = state["pet"]
    pet.activity = PetActivity.IDLE
    return {"pet": pet, "user_input": state.get("user_input", ""), "response": state.get("response", "")}


def chat_node(state: GraphState) -> dict:
    pet = state["pet"]
    user_input = state.get("user_input", "").strip()
    if not user_input:
        return {"pet": pet, "response": state.get("response", ""), "new_memories": []}

    pet.activity = PetActivity.INTERACTING
    pet.record_interaction()

    if pet.pending_memory_update:
        intent = pending_confirmation_intent(user_input)
        if intent == "yes":
            write_result = apply_pending_memory_update(pet)
        elif intent == "no":
            write_result = reject_pending_memory_update(pet)
        else:
            write_result = MemoryWriteResult(pending_memory_prompt(pet), [], [])
        reply = write_result.message
        new_memories = write_result.memories
        retired_memory_ids = write_result.retired_memory_ids
        pet.conversation_history.extend([{"role": "user", "content": user_input}, {"role": "assistant", "content": reply}])
        pet.conversation_history = pet.conversation_history[-50:]
        return {
            "pet": pet,
            "response": reply,
            "new_memories": new_memories,
            "retired_memory_ids": retired_memory_ids,
        }

    pet.add_short_memory(f"主人刚才说：{user_input}", importance=min(0.8, max(0.3, len(user_input) / 80)))

    quick_reply, quick_memories = _handle_profile_update(user_input, pet)
    retired_memory_ids: list[int] = []
    if quick_reply:
        reply = quick_reply
        new_memories = quick_memories
    elif not config.llm.is_valid:
        new_memories = []
        if user_input.startswith("记住"):
            result = save_memory_with_policy(pet, user_input[2:])
            reply, new_memories = result.message, result.memories
        elif "你叫" in user_input or "你名字" in user_input:
            reply = f"我叫{pet.display_name}，头上的小芽会跟着我摇哦！"
        elif "记得" in user_input and pet.long_term_memories:
            reply = "我记得，" + pet.long_term_memories[0].content
        elif any(w in user_input for w in ("你好", "嗨", "早安", "晚安")):
            reply = (pet.owner_name or "主人") + "，我在这里呀，来贴贴～"
        elif any(w in user_input for w in ('紧张', '焦虑', '压力', '担心')):
            reply = "听起来心里有点绷着。想说说最担心哪一部分吗？"
        elif any(w in user_input for w in ('不开心', '难过', '委屈', '失落', '孤独', '孤单', '伤心')):
            reply = "我在这儿。你可以慢慢说，也可以只摸摸我的头。"
        elif any(w in user_input for w in ('累', '烦', '困', '陪我')):
            reply = "那我靠过来一点，陪你安静地歇一会儿。"
        elif any(w in user_input for w in ('开心', '通过了', '成功', '考过', '太好了')):
            reply = "太好啦！我想听听，今天最开心的是哪一刻？"
        elif any(w in user_input for w in ('明天', '后天')):
            reply = "这件事对你来说怎么样？有点期待，还是有点担心？"
        else:
            reply = "我在听呢。离线时我只会简单回应，你也可以说“记住”让我记下一件事。"
    else:
        agent = PetAgent(
            skill_manager=state.get("skill_manager") if "skill_manager" in state else None,
            reasoning_mode=bool(state.get("reasoning_mode", False)),
            )
        result = agent.chat(user_input, pet)
        reply = result.reply
        new_memories = result.new_memories
        retired_memory_ids = result.retired_memory_ids

    pet.conversation_history.extend([{"role": "user", "content": user_input}, {"role": "assistant", "content": reply}])
    pet.conversation_history = pet.conversation_history[-50:]
    return {"pet": pet, "response": reply, "new_memories": new_memories, "retired_memory_ids": retired_memory_ids}


def update_node(state: GraphState) -> dict:
    pet = state["pet"]
    store = state["store"]
    pet.changed = False
    with store.transaction():
        store.promote_short_term(pet)
        store.delete_memories(state.get("retired_memory_ids", []))
        for mem in state.get("new_memories", []):
            store.save_memory(mem)
        if state.get("user_input", "").strip():
            store.save_chat("user", state["user_input"])
            store.save_chat("assistant", state["response"])
        store.save_pet_state(pet)
        if state.get("new_memories") or state.get("retired_memory_ids"):
            pet._archived_keys = store.archive_keys()
    return {"pet": pet, "response": state.get("response", "")}


def build_pet_graph():
    builder = StateGraph(GraphState)
    builder.add_node("idle", idle_node)
    builder.add_node("chat", chat_node)
    builder.add_node("update", update_node)
    builder.add_edge(START, "idle")

    def route_from_idle(state: GraphState) -> str:
        return "chat" if state.get("user_input", "").strip() else "update"

    builder.add_conditional_edges("idle", route_from_idle, {"chat": "chat", "update": "update"})
    builder.add_edge("chat", "update")
    builder.add_edge("update", END)
    return builder.compile()


def serialized(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return call


class PetBrain:
    def __init__(self):
        self._lock = threading.RLock()
        self.graph = build_pet_graph()
        self.store = PetMemoryStore()
        self.skill_manager = SkillManager()
        self.reasoning_mode = False
        self.state = self._load_or_create()
        self.last_tick = dt.datetime.now()

    def _load_or_create(self) -> PetState:
        loaded = self.store.load_pet_state()
        if loaded:
            if not loaded.owner_name and loaded.intimacy <= 0 and loaded.name in {"小宠", "灏忓疇"}:
                loaded.name = ""
            loaded.long_term_memories = self.store.get_important_memories(limit=40) or loaded.long_term_memories
            loaded.conversation_history = self.store.get_chat_history(limit=30)
            loaded._archived_keys = self.store.archive_keys()
            return loaded
        state = PetState(name="")
        if config.pet.name and config.pet.name != "小宠":
            state.name = config.pet.name
        return state

    def tick(self) -> None:
        if not self._lock.acquire(blocking=False):
            return
        try:
            now = dt.datetime.now()
            whole = int((now - self.last_tick).total_seconds() // 60)
            if whole > 0:
                self.state.tick(minutes=whole)
                self.last_tick += timedelta(minutes=whole)
            elif whole < 0:
                self.last_tick = now
        finally:
            self._lock.release()

    @serialized
    def chat(self, user_input: str) -> str:
        user_input = user_input.strip()
        if not user_input:
            return ""
        self.tick()
        initial_state: GraphState = {
            "pet": deepcopy(self.state),
            "store": self.store,
            "user_input": user_input,
            "response": "",
            "new_memories": [],
            "retired_memory_ids": [],
            "reasoning_mode": self.reasoning_mode,
            "skill_manager": self.skill_manager,
        }
        result = self.graph.invoke(initial_state)
        self.state = result["pet"]
        return result.get("response", "我还在想怎么回答你...")

    @serialized
    def clear_history(self):
        state = deepcopy(self.state)
        state.conversation_history.clear()
        state.short_term_memories.clear()
        state.pending_memory_update = None
        with self.store.transaction():
            self.store.clear_chat_history()
            self.store.save_pet_state(state)
        self.state = state

    @serialized
    def set_profile(self, name, owner):
        state = deepcopy(self.state)
        if (name, owner) == (state.name, state.owner_name):
            return
        state.pending_memory_update = None
        # The settings form is an explicit confirmation. Retire obsolete profile facts.
        with self.store.transaction():
            for key, value, prefix in (
                ("name", name, "主人给我起名叫 "),
                ("owner_name", owner, "主人的名字/称呼是 "),
            ):
                if value == getattr(state, key):
                    continue
                setattr(state, key, value)
                obsolete = [m for m in self.store.get_important_memories(-1)
                            if m.category == "profile" and m.content.startswith(prefix)]
                self.store.delete_memories([m.id for m in obsolete])
                if value:
                    self.store.save_memory(state.add_long_memory(prefix + value, .95, "profile"))
            state.long_term_memories = self.store.get_important_memories(40)
            state._archived_keys = self.store.archive_keys()
            self.store.save_pet_state(state)
        self.state = state

    def get_status_text(self) -> str:
        name = self.state.display_name
        owner = self.state.owner_display_name
        return (
            f"{name} | {self.state.relationship_label} | 主人: {owner} | "
            f"饱食 {self.state.hunger:.0f} 精力 {self.state.energy:.0f} "
            f"快乐 {self.state.happiness:.0f} 亲密 {self.state.intimacy:.0f} Lv.{self.state.level}"
        )
    def toggle_reasoning_mode(self) -> bool:
        self.reasoning_mode = not self.reasoning_mode
        return self.reasoning_mode

    def set_reasoning_mode(self, enabled: bool) -> None:
        self.reasoning_mode = bool(enabled)

    def get_reasoning_mode_text(self) -> str:
        return "推理模式" if self.reasoning_mode else "普通模式"
    
    @serialized
    def pet(self) -> None:
        self.state.record_interaction(intimacy=1.2, trust=0.6, exp=4)
        self.save()

    @serialized
    def feed(self, amount: float = 25.0) -> None:
        self.state.hunger = min(100, self.state.hunger + amount)
        self.state.record_interaction(intimacy=0.8, trust=0.3, exp=3)
        self.store.save_pet_state(self.state)

    @serialized
    def play(self) -> None:
        self.state.happiness = min(100, self.state.happiness + 15)
        self.state.energy = max(0, self.state.energy - 10)
        self.state.hunger = max(0, self.state.hunger - 5)
        self.state.record_interaction(intimacy=1.5, trust=0.8, exp=8)
        self.store.save_pet_state(self.state)

    @serialized
    def sleep(self) -> None:
        self.state.activity = PetActivity.SLEEPING
        self.state.energy = min(100, self.state.energy + 40)
        self.state.hunger = max(0, self.state.hunger - 5)
        self.state.record_interaction(intimacy=0.5, trust=0.3, exp=2)
        self.store.save_pet_state(self.state)

    @serialized
    def reload_skills(self) -> list[dict[str, str]]:
        self.skill_manager.reload()
        return self.skill_manager.list_skills()

    @serialized
    def save(self) -> None:
        self.store.save_pet_state(self.state)


def _handle_profile_update(text: str, pet: PetState) -> tuple[str, list[Memory]]:
    pet_name = extract_pet_name(text)
    if pet_name:
        result = save_pet_name_with_policy(pet, pet_name)
        return result.message, result.memories

    owner_name = extract_owner_name(text)
    if owner_name:
        result = save_owner_name_with_policy(pet, owner_name)
        return result.message, result.memories

    return "", []
