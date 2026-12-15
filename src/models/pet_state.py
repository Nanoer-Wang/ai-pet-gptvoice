from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class PetMood(str, Enum):
    HAPPY = "happy"
    NEUTRAL = "neutral"
    SAD = "sad"
    HUNGRY = "hungry"
    SLEEPY = "sleepy"
    EXCITED = "excited"
    ANGRY = "angry"
    SHY = "shy"


class PetActivity(str, Enum):
    IDLE = "idle"
    INTERACTING = "interacting"
    SLEEPING = "sleeping"
    EATING = "eating"
    THINKING = "thinking"
    PLAYING = "playing"
    LISTENING = "listening"
    SPEAKING = "speaking"


class MemoryKind(str, Enum):
    SHORT_TERM = "short_term"
    LONG_TERM = "long_term"
    PROFILE = "profile"
    EVENT = "event"
    SKILL = "skill"


@dataclass
class Memory:
    id: int = 0
    content: str = ""
    timestamp: dt.datetime = field(default_factory=dt.datetime.now)
    importance: float = 0.5
    category: str = "conversation"
    kind: MemoryKind = MemoryKind.SHORT_TERM
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        data["kind"] = self.kind.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Memory":
        payload = dict(data)
        timestamp = payload.get("timestamp")
        if isinstance(timestamp, str):
            payload["timestamp"] = dt.datetime.fromisoformat(timestamp)
        kind = payload.get("kind", MemoryKind.SHORT_TERM)
        payload["kind"] = kind if isinstance(kind, MemoryKind) else MemoryKind(kind)
        payload.setdefault("metadata", {})
        return cls(**payload)


@dataclass
class PetPersonality:
    traits: list[str] = field(default_factory=lambda: ["好奇", "黏人", "有点怕生", "喜欢被陪伴"])
    likes: list[str] = field(default_factory=lambda: ["被摸头", "聊天", "听主人说今天发生了什么"])
    dislikes: list[str] = field(default_factory=lambda: ["长时间没人理", "突然的大声责备"])
    backstory: str = "你是刚来到桌面的数字小生命，还在学习主人和这个世界。"

    def describe(self) -> str:
        return (
            f"性格：{'、'.join(self.traits)}\n"
            f"喜欢：{'、'.join(self.likes)}\n"
            f"不喜欢：{'、'.join(self.dislikes)}\n"
            f"背景：{self.backstory}"
        )


@dataclass
class PetState:
    name: str = ""
    owner_name: str = ""
    personality: PetPersonality = field(default_factory=PetPersonality)

    hunger: float = 55.0
    energy: float = 65.0
    happiness: float = 45.0
    health: float = 100.0

    intimacy: float = 0.0
    trust: float = 0.0
    level: int = 1
    experience: float = 0.0

    mood: PetMood = PetMood.SHY
    activity: PetActivity = PetActivity.IDLE
    last_interaction: str | None = None

    conversation_history: list[dict[str, str]] = field(default_factory=list)
    short_term_memories: list[Memory] = field(default_factory=list)
    long_term_memories: list[Memory] = field(default_factory=list)
    pending_response: str = ""
    pending_memory_update: dict[str, Any] | None = None
    changed: bool = False
    life: dict[str, Any] = field(default_factory=dict)
    revision: str = ""

    @property
    def display_name(self) -> str:
        return self.name or "未命名"

    @property
    def owner_display_name(self) -> str:
        return self.owner_name or "还不认识的主人"

    @property
    def relationship_label(self) -> str:
        if self.intimacy < 15:
            return "陌生"
        if self.intimacy < 40:
            return "熟悉"
        if self.intimacy < 75:
            return "亲近"
        return "依赖"

    @property
    def memories(self) -> list[Memory]:
        return self.long_term_memories

    def derive_mood(self) -> PetMood:
        if self.hunger < 20:
            return PetMood.HUNGRY
        if self.energy < 15:
            return PetMood.SLEEPY
        if self.happiness > 85:
            return PetMood.EXCITED
        if self.happiness > 70:
            return PetMood.HAPPY
        if self.happiness < 18:
            return PetMood.ANGRY if self.trust < 20 else PetMood.SAD
        if self.happiness < 30:
            return PetMood.SAD
        if self.trust < 10:
            return PetMood.SHY
        return PetMood.NEUTRAL

    def tick(self, minutes: int = 1) -> None:
        decay = 0.5 * minutes / 5
        self.hunger = max(0, self.hunger - decay)
        self.energy = max(0, self.energy - decay * 0.3)
        self.happiness = max(0, self.happiness - decay * 0.15)
        self.mood = self.derive_mood()
        self.changed = True

    def add_experience(self, amount: float) -> None:
        self.experience += amount
        while self.experience >= 100:
            self.level += 1
            self.experience -= 100

    def record_interaction(self, intimacy: float = 1.0, trust: float = 0.6, exp: float = 3.0) -> None:
        self.intimacy = min(100, self.intimacy + intimacy)
        self.trust = min(100, self.trust + trust)
        self.happiness = min(100, self.happiness + 1.5)
        self.last_interaction = dt.datetime.now().isoformat()
        self.add_experience(exp)
        self.mood = self.derive_mood()
        self.changed = True

    def set_name(self, name: str) -> None:
        self.name = name.strip()
        self.record_interaction(intimacy=3, trust=2, exp=5)

    def set_owner_name(self, owner_name: str) -> None:
        self.owner_name = owner_name.strip()
        self.record_interaction(intimacy=4, trust=3, exp=6)

    def add_short_memory(self, content: str, importance: float = 0.4, category: str = "conversation") -> Memory:
        mem = Memory(content=content, importance=importance, category=category, kind=MemoryKind.SHORT_TERM)
        self.short_term_memories.append(mem)
        self.short_term_memories = self.short_term_memories[-20:]
        return mem

    def add_long_memory(self, content: str, importance: float = 0.7, category: str = "event") -> Memory:
        mem = Memory(content=content, importance=importance, category=category, kind=MemoryKind.LONG_TERM)
        self.long_term_memories.append(mem)
        self.long_term_memories.sort(key=lambda m: (m.importance, m.timestamp), reverse=True)
        self.long_term_memories = self.long_term_memories[:120]
        return mem

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["mood"] = self.mood.value
        data["activity"] = self.activity.value
        data["short_term_memories"] = [m.to_dict() for m in self.short_term_memories]
        data["long_term_memories"] = [m.to_dict() for m in self.long_term_memories]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PetState":
        payload = dict(data)
        if "memories" in payload and "long_term_memories" not in payload:
            payload["long_term_memories"] = payload.pop("memories")
        payload["mood"] = PetMood(payload.get("mood", PetMood.SHY))
        payload["activity"] = PetActivity(payload.get("activity", PetActivity.IDLE))
        payload["short_term_memories"] = [Memory.from_dict(m) for m in payload.get("short_term_memories", [])]
        payload["long_term_memories"] = [Memory.from_dict(m) for m in payload.get("long_term_memories", [])]
        personality = payload.get("personality")
        if isinstance(personality, dict):
            payload["personality"] = PetPersonality(**personality)
        payload.setdefault("name", "")
        payload.setdefault("owner_name", "")
        return cls(**{k: v for k, v in payload.items() if k in cls.__dataclass_fields__})

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, text: str) -> "PetState":
        return cls.from_dict(json.loads(text))
