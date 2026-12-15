"""Shared save format and atomic memory management. No model settings in a handoff."""
import math
import secrets
from copy import deepcopy
from src.models.pet_state import Memory, MemoryKind, PetActivity
from src.memory_policy import _normalize


def stamp(state):
    state.revision = secrets.token_hex(12)


def check_life(data):
    if not isinstance(data, dict):
        raise ValueError
    result = {}
    for key, allowed in {
        "mode": ("quiet", "natural", "lively", "focus"),
        "kind": ("cat", "bunny", "pup"),
        "temper": ("gentle", "curious", "cheerful"),
        "wear": ("leaf", "bow", "star", "flower"),
        "room": ("garden", "dusk", "night"),
        "mood": ("calm", "excited", "sleepy", "close", "soft")
    }.items():
        if data.get(key) in allowed:
            result[key] = data[key]
    for key in ("care", "roam", "music"):
        if key in data:
            result[key] = bool(data[key])
    for key in ("last", "greeted", "lastCare", "patCount", "playCount", "created"):
        if key in data:
            result[key] = max(0, min(int(data[key]), 10**14))
    for key, limit in (("diary",80), ("events",24)):
        result[key] = [{"text":str(x["text"])[:160], "at":int(x["at"]), "done":bool(x.get("done"))}
                       for x in data.get(key, [])[:limit]]
    return result


def edit_memory(brain, args):
    s = deepcopy(brain.state)
    store = brain.store
    old, new = args["old"], args["text"].strip()[:500]
    with store.transaction():
        rows = store.get_important_memories(-1)
        match = [m for m in rows if m.content == old]
        if not match or any(m.category == "profile" for m in match):
            return False
        store.delete_memories([m.id for m in match])
        if new and not any(_normalize(m.content)==_normalize(new) for m in rows if m not in match):
            store.save_memory(Memory(content=new, importance=.9, category="event", kind=MemoryKind.LONG_TERM))
        s.long_term_memories = store.get_important_memories(40)
        s._archived_keys = store.archive_keys()
        s.short_term_memories = [m for m in s.short_term_memories if old not in m.content]
        stamp(s)
        store.save_pet_state(s)
    brain.state = s
    return True


def export_pet(brain):
    s = brain.state
    return dict(name=s.name, owner=s.owner_name, hunger=s.hunger, energy=s.energy,
                happiness=s.happiness, bond=s.intimacy, trust=s.trust, level=s.level,
                experience=s.experience, history=s.conversation_history[-30:],
                memories=[m.content for m in brain.store.get_important_memories(-1)
                          if m.category != "profile"][:80],
                life=check_life(s.life))


def import_pet(brain, data):
    s = deepcopy(brain.state)
    store = brain.store
    if not isinstance(data["name"],str) or not data["name"].strip():
        raise ValueError
    s.name, s.owner_name = data["name"][:16], str(data["owner"])[:16]
    for prop, key in (("hunger","hunger"), ("energy","energy"), ("happiness","happiness"),
                      ("intimacy","bond"), ("experience","experience"), ("trust","trust")):
        v = float(data.get(key,data["bond"]))
        if not math.isfinite(v) or not 0 <= v <= 100:
            raise ValueError
        setattr(s, prop, v)
    s.level = max(1,min(int(data["level"]), 100000))
    s.life = check_life(data["life"])
    s.mood = s.derive_mood()
    s.activity = PetActivity.IDLE
    s.conversation_history = []
    s.pending_memory_update = None
    s.short_term_memories = []
    s.long_term_memories = []
    history = data["history"][-30:]
    if len(history)%2:
        raise ValueError
    for i, record in enumerate(history):
        if record["role"] != ("user","assistant")[i%2] or not isinstance(record["content"], str):
            raise ValueError
        s.conversation_history.append(dict(role=record["role"],content=record["content"][:24000]))
    with store.transaction():
        store.delete_memories([m.id for m in store.get_important_memories(-1)])
        for text in reversed(data["memories"][:80]):
            if not isinstance(text,str) or not text.strip():
                raise ValueError
            store.save_memory(s.add_long_memory(text[:500],.8,"event"))
        for value, prefix in [(s.name,"主人给我起名叫 "), (s.owner_name,"主人的名字/称呼是 ")]:
            if value:
                store.save_memory(s.add_long_memory(prefix+value,.95,"profile"))
        s._archived_keys = store.archive_keys()
        store.clear_chat_history()
        for m in s.conversation_history:
            store.save_chat(m["role"],m["content"])
        stamp(s)
        store.save_pet_state(s)
    brain.state = s
