from __future__ import annotations

import re
from dataclasses import dataclass

from src.models.pet_state import Memory, PetState


_NAME_RE = r"([\w\u4e00-\u9fff·-]{1,16})"
_INVALID_NAMES = {"什么", "啥", "谁", "哪位", "名字", "名称", "什么名字", "什么呢", "啥名字", "起床", "什么呀", "什么啊"}


@dataclass
class MemoryWriteResult:
    message: str
    memories: list[Memory]
    retired_memory_ids: list[int]


def extract_owner_name(text: str) -> str | None:
    matches = _extract_names(text, [rf"^\s*(?:以后|请|你可以)?(?:我叫|叫我|称呼我为|我的名字是)\s*{_NAME_RE}[。！!]*$"])
    return matches[-1] if matches else None


def extract_pet_name(text: str) -> str | None:
    matches = _extract_names(text, [rf"^\s*(?:以后|我|以后我)?(?:叫你|你叫|给你起名叫|你就叫)\s*{_NAME_RE}[。！!]*$"])
    return matches[-1] if matches else None


def save_owner_name_with_policy(state: PetState, name: str) -> MemoryWriteResult:
    name = _clean_name(name)
    if not name:
        return MemoryWriteResult("这个称呼我没听清，可以再说一次吗？", [], [])

    content = f"主人的名字/称呼是 {name}"
    return _save_profile_fact(
        state=state,
        fact_key="owner_name",
        new_value=name,
        content=content,
        importance=0.95,
        category="profile",
        duplicate_message=f"我已经记得你叫 {name} 啦。",
        saved_message=f"我记住啦，{name}。以后我会这样认出你。",
        conflict_message=lambda old, new: f"我之前记的是“{old}”，现在要改成“{new}”吗？请回复“确认更新”或“不更新”。",
    )


def save_pet_name_with_policy(state: PetState, name: str) -> MemoryWriteResult:
    name = _clean_name(name)
    if not name:
        return MemoryWriteResult("这个名字我没听清，可以再说一次吗？", [], [])

    content = f"主人给我起名叫 {name}"
    return _save_profile_fact(
        state=state,
        fact_key="pet_name",
        new_value=name,
        content=content,
        importance=0.95,
        category="profile",
        duplicate_message=f"我已经记得自己叫 {name} 啦。",
        saved_message=f"好呀，我以后就叫 {name} 了。",
        conflict_message=lambda old, new: f"我之前记得自己叫“{old}”，现在要改成“{new}”吗？请回复“确认更新”或“不更新”。",
    )


def save_memory_with_policy(
    state: PetState,
    content: str,
    importance: float = 0.7,
    category: str = "event",
) -> MemoryWriteResult:
    content = (content or "").strip()
    if not content:
        return MemoryWriteResult("这条记忆是空的，我先不保存。", [], [])

    owner_name = _extract_owner_fact(content)
    if owner_name:
        return save_owner_name_with_policy(state, owner_name)

    pet_name = _extract_pet_fact(content)
    if pet_name:
        return save_pet_name_with_policy(state, pet_name)

    normalized = _normalize(content)
    if normalized in getattr(state, "_archived_keys", set()):
        return MemoryWriteResult("这条长期记忆已经有了，我不会重复保存。", [], [])
    for mem in state.long_term_memories:
        if _normalize(mem.content) == normalized:
            return MemoryWriteResult("这条长期记忆已经有了，我不会重复保存。", [], [])

    mem = state.add_long_memory(content, importance=max(0.0, min(1.0, importance)), category=category)
    return MemoryWriteResult("已记住。", [mem], [])


def pending_confirmation_intent(text: str) -> str:
    cleaned = _normalize(text)
    yes_words = {"确认", "确认更新", "更新", "是", "是的", "对", "可以", "改", "改成新的", "保存新的"}
    no_words = {"不", "不更新", "不要", "别改", "取消", "不用", "保持原来", "不保存"}
    if cleaned in {_normalize(word) for word in yes_words}:
        return "yes"
    if cleaned in {_normalize(word) for word in no_words}:
        return "no"
    if any(word in cleaned for word in ("不更新", "别改", "不要改", "不改", "不确认", "取消")):
        return "no"
    return ""


def apply_pending_memory_update(state: PetState) -> MemoryWriteResult:
    pending = state.pending_memory_update or {}
    action = pending.get("action", "")
    value = str(pending.get("value", "")).strip()
    content = str(pending.get("content", "")).strip()
    retired_ids = _positive_ints(pending.get("retired_memory_ids", []))
    retired_contents = [str(item) for item in pending.get("retired_memory_contents", [])]

    _remove_retired_memories(state, retired_ids, retired_contents)

    if action == "set_owner_name":
        state.set_owner_name(value)
        mem = state.add_long_memory(content or f"主人的名字/称呼是 {value}", 0.95, "profile")
        state.pending_memory_update = None
        return MemoryWriteResult(f"已更新，我以后就记你叫 {value}。", [mem], retired_ids)

    if action == "set_pet_name":
        state.set_name(value)
        mem = state.add_long_memory(content or f"主人给我起名叫 {value}", 0.95, "profile")
        state.pending_memory_update = None
        return MemoryWriteResult(f"已更新，我以后就叫 {value}。", [mem], retired_ids)

    state.pending_memory_update = None
    return MemoryWriteResult("这条待确认记忆已经失效，我先不更新。", [], retired_ids)


def reject_pending_memory_update(state: PetState) -> MemoryWriteResult:
    state.pending_memory_update = None
    state.changed = True
    return MemoryWriteResult("好，我不更新长期记忆，还是按之前记的来。", [], [])


def pending_memory_prompt(state: PetState) -> str:
    pending = state.pending_memory_update or {}
    old = pending.get("old_value", "之前的记录")
    new = pending.get("value", "新的记录")
    return f"这条长期记忆还没确认：要把“{old}”更新成“{new}”吗？请回复“确认更新”或“不更新”。"


def _save_profile_fact(
    state: PetState,
    fact_key: str,
    new_value: str,
    content: str,
    importance: float,
    category: str,
    duplicate_message: str,
    saved_message: str,
    conflict_message,
) -> MemoryWriteResult:
    current_value = state.owner_name if fact_key == "owner_name" else state.name
    related = _find_related_profile_memories(state, fact_key)
    conflicting = [mem for mem, value in related if value and value != new_value]
    duplicate = any(value == new_value for _mem, value in related)

    if current_value and current_value != new_value:
        conflicting.append(Memory(content=f"当前记录：{current_value}", category=category))
    elif current_value == new_value and duplicate:
        return MemoryWriteResult(duplicate_message, [], [])

    if conflicting:
        old_value = _profile_value_from_memory(conflicting[0], fact_key) or current_value or "旧记录"
        state.pending_memory_update = {
            "action": "set_owner_name" if fact_key == "owner_name" else "set_pet_name",
            "value": new_value,
            "old_value": old_value,
            "content": content,
            "retired_memory_ids": [mem.id for mem in conflicting if mem.id],
            "retired_memory_contents": [mem.content for mem in conflicting],
        }
        state.changed = True
        return MemoryWriteResult(conflict_message(old_value, new_value), [], [])

    if fact_key == "owner_name":
        state.set_owner_name(new_value)
    else:
        state.set_name(new_value)
    if duplicate:
        return MemoryWriteResult(duplicate_message, [], [])

    mem = state.add_long_memory(content, importance=importance, category=category)
    return MemoryWriteResult(saved_message, [mem], [])


def _extract_names(text: str, patterns: list[str]) -> list[str]:
    names: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            name = _clean_name(match.group(1))
            if name:
                names.append(name)
    return names


def _clean_name(name: str) -> str:
    name = re.sub(r"[，。！？、,.!?；;：:\s]+$", "", (name or "").strip())
    if name in _INVALID_NAMES:
        return ""
    return name


def _extract_owner_fact(content: str) -> str | None:
    patterns = [
        rf"(?:主人的名字/称呼是|主人称呼已保存为|主人称呼是|主人名字是|主人叫|主人告诉我(?:他|她)?叫|主人说(?:他|她)?叫|用户说(?:他|她)?叫)\s*{_NAME_RE}",
        rf"^\s*(?:以后|请|你可以)?(?:我叫|叫我|称呼我为|我的名字是)\s*{_NAME_RE}[。！!]*$",
    ]
    names = _extract_names(content, patterns)
    return names[-1] if names else None


def _extract_pet_fact(content: str) -> str | None:
    patterns = [
        rf"(?:主人给我起名叫|我的名字已保存为|我的名字是|宠物名字是|以后你叫|你叫|叫你)\s*{_NAME_RE}",
    ]
    names = _extract_names(content, patterns)
    return names[-1] if names else None


def _find_related_profile_memories(state: PetState, fact_key: str) -> list[tuple[Memory, str]]:
    related: list[tuple[Memory, str]] = []
    for mem in state.long_term_memories:
        value = _profile_value_from_memory(mem, fact_key)
        if value:
            related.append((mem, value))
    return related


def _profile_value_from_memory(mem: Memory, fact_key: str) -> str:
    if fact_key == "owner_name":
        return _extract_owner_fact(mem.content) or ""
    if fact_key == "pet_name":
        return _extract_pet_fact(mem.content) or ""
    return ""


def _remove_retired_memories(state: PetState, ids: list[int], contents: list[str]) -> None:
    normalized_contents = {_normalize(content) for content in contents}
    state.long_term_memories = [
        mem
        for mem in state.long_term_memories
        if not ((mem.id and mem.id in ids) or _normalize(mem.content) in normalized_contents)
    ]
    state.changed = True


def _positive_ints(values) -> list[int]:
    result: list[int] = []
    for value in values:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            result.append(number)
    return result


def _normalize(text: str) -> str:
    return re.sub(r"[\s，。！？、,.!?；;：:\"'“”‘’（）()\[\]{}<>《》]+", "", (text or "").lower())
