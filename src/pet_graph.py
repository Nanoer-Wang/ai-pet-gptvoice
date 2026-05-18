from __future__ import annotations

import datetime as dt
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


def idle_node(state: GraphState) -> dict:
    pet = state["pet"]
    pet.tick(minutes=1)
    pet.activity = PetActivity.IDLE
    return {"pet": pet, "user_input": state.get("user_input", ""), "response": state.get("response", "")}


def chat_node(state: GraphState) -> dict:
    pet = state["pet"]
    user_input = state.get("user_input", "").strip()
    if not user_input:
        return {"pet": pet, "response": state.get("response", ""), "new_memories": []}

    pet.activity = PetActivity.INTERACTING
    pet.record_interaction()
    pet.conversation_history.append({"role": "user", "content": user_input})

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
        pet.conversation_history.append({"role": "assistant", "content": reply})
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
    else:
        agent = PetAgent(
            skill_manager=state.get("skill_manager") if "skill_manager" in state else None,
            reasoning_mode=bool(state.get("reasoning_mode", False)),
            )
        result = agent.chat(user_input, pet)
        reply = result.reply
        new_memories = result.new_memories
        retired_memory_ids = result.retired_memory_ids

    pet.conversation_history.append({"role": "assistant", "content": reply})
    pet.conversation_history = pet.conversation_history[-50:]
    return {"pet": pet, "response": reply, "new_memories": new_memories, "retired_memory_ids": retired_memory_ids}


def update_node(state: GraphState) -> dict:
    pet = state["pet"]
    store = PetMemoryStore()
    store.promote_short_term(pet)
    store.delete_memories(state.get("retired_memory_ids", []))
    store.save_pet_state(pet)

    for mem in state.get("new_memories", []):
        store.save_memory(mem)

    if pet.conversation_history:
        last = pet.conversation_history[-1]
        if last["role"] == "assistant" and len(pet.conversation_history) >= 2:
            user_msg = pet.conversation_history[-2]
            store.save_chat("user", user_msg["content"])
            store.save_chat("assistant", last["content"])
        elif last["role"] == "user":
            store.save_chat("user", last["content"])

    pet.changed = False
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


class PetBrain:
    def __init__(self):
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
            loaded.conversation_history = self.store.get_chat_history(limit=30) or loaded.conversation_history
            return loaded
        state = PetState(name="")
        if config.pet.name and config.pet.name != "小宠":
            state.name = config.pet.name
        return state

    def tick(self) -> None:
        now = dt.datetime.now()
        elapsed = (now - self.last_tick).total_seconds() / 60
        self.last_tick = now
        if elapsed > 0.5:
            self.state.tick(minutes=max(1, int(elapsed)))

    def chat(self, user_input: str) -> str:
        self.tick()
        initial_state: GraphState = {
            "pet": self.state,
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
    
    def feed(self, amount: float = 25.0) -> None:
        self.state.hunger = min(100, self.state.hunger + amount)
        self.state.record_interaction(intimacy=0.8, trust=0.3, exp=3)
        self.store.save_pet_state(self.state)

    def play(self) -> None:
        self.state.happiness = min(100, self.state.happiness + 15)
        self.state.energy = max(0, self.state.energy - 10)
        self.state.hunger = max(0, self.state.hunger - 5)
        self.state.record_interaction(intimacy=1.5, trust=0.8, exp=8)
        self.store.save_pet_state(self.state)

    def sleep(self) -> None:
        self.state.activity = PetActivity.SLEEPING
        self.state.energy = min(100, self.state.energy + 40)
        self.state.hunger = max(0, self.state.hunger - 5)
        self.state.record_interaction(intimacy=0.5, trust=0.3, exp=2)
        self.store.save_pet_state(self.state)

    def reload_skills(self) -> list[dict[str, str]]:
        self.skill_manager.reload()
        return self.skill_manager.list_skills()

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
