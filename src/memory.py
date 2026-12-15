from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager, closing
import sqlite3
from pathlib import Path

from src.config import config
from src.models.pet_state import Memory, MemoryKind, PetState


class PetMemoryStore:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (config.pet.save_dir / "pet_data.db")
        self._active = None
        self._init_db()

    @contextmanager
    def transaction(self):
        # A turn owns its store. All nested writes share its transaction.
        if self._active is not None:
            yield self._active
            return
        with closing(sqlite3.connect(str(self.db_path))) as conn, conn:
            self._active = conn
            try:
                yield conn
            finally:
                self._active = None

    def archive_keys(self) -> set[str]:
        from src.memory_policy import _normalize
        with self.transaction() as conn:
            return {_normalize(row[0]) for row in conn.execute(
                "SELECT content FROM memories WHERE kind = ?", (MemoryKind.LONG_TERM.value,)
            )}

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pet_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    name TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    importance REAL DEFAULT 0.5,
                    category TEXT DEFAULT 'conversation'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
                """
            )
            self._ensure_column(conn, "memories", "kind", "TEXT DEFAULT 'short_term'")
            self._ensure_column(conn, "memories", "metadata_json", "TEXT DEFAULT '{}'")

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def save_pet_state(self, state: PetState) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO pet_state (id, name, state_json, updated_at)
                VALUES (1, ?, ?, ?)
                """,
                (state.display_name, json.dumps({**state.to_dict(), "conversation_history": []}, ensure_ascii=False), dt.datetime.now().isoformat()),
            )

    def load_pet_state(self) -> PetState | None:
        with self.transaction() as conn:
            row = conn.execute("SELECT state_json FROM pet_state WHERE id = 1").fetchone()
        if not row:
            return None
        try:
            return PetState.from_json(row[0])
        except Exception:
            return None

    def save_memory(self, memory: Memory) -> int:
        with self.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO memories (content, timestamp, importance, category, kind, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    memory.content,
                    memory.timestamp.isoformat(),
                    memory.importance,
                    memory.category,
                    memory.kind.value,
                    json.dumps(memory.metadata, ensure_ascii=False),
                ),
            )
            memory.id = int(cur.lastrowid or 0)
            return memory.id

    def delete_memories(self, ids: list[int]) -> None:
        valid_ids: list[int] = []
        for item in ids:
            try:
                memory_id = int(item)
            except (TypeError, ValueError):
                continue
            if memory_id > 0:
                valid_ids.append(memory_id)
        ids = valid_ids
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        with self.transaction() as conn:
            conn.execute(f"DELETE FROM memories WHERE id IN ({placeholders})", ids)

    def get_memories(self, kind: MemoryKind | None = None, limit: int = 20) -> list[Memory]:
        params: list[object] = []
        where = ""
        if kind is not None:
            where = "WHERE kind = ?"
            params.append(kind.value)
        params.append(limit)
        with self.transaction() as conn:
            rows = conn.execute(
                f"""
                SELECT id, content, timestamp, importance, category, kind, metadata_json
                FROM memories {where}
                ORDER BY importance DESC, timestamp DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self._row_to_memory(row) for row in rows]

    def get_important_memories(self, limit: int = 20) -> list[Memory]:
        return self.get_memories(MemoryKind.LONG_TERM, limit)

    def get_recent_memories(self, limit: int = 10) -> list[Memory]:
        with self.transaction() as conn:
            rows = conn.execute(
                """
                SELECT id, content, timestamp, importance, category, kind, metadata_json
                FROM memories
                ORDER BY timestamp DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_memory(row) for row in rows]

    @staticmethod
    def _row_to_memory(row: tuple) -> Memory:
        metadata = {}
        if len(row) > 6 and row[6]:
            try:
                metadata = json.loads(row[6])
            except json.JSONDecodeError:
                metadata = {}
        return Memory(
            id=row[0],
            content=row[1],
            timestamp=dt.datetime.fromisoformat(row[2]),
            importance=float(row[3]),
            category=row[4],
            kind=MemoryKind(row[5] or MemoryKind.SHORT_TERM.value),
            metadata=metadata,
        )

    def save_chat(self, role: str, content: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO chat_history (role, content, timestamp) VALUES (?, ?, ?)",
                (role, content, dt.datetime.now().isoformat()),
            )

    def get_chat_history(self, limit: int = 30) -> list[dict[str, str]]:
        with self.transaction() as conn:
            rows = conn.execute(
                "SELECT role, content FROM chat_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"role": role, "content": content} for role, content in reversed(rows)]

    def clear_chat_history(self) -> None:
        with self.transaction() as conn:
            conn.execute("DELETE FROM chat_history")

    def promote_short_term(self, state: PetState) -> None:
        promoted: list[Memory] = []
        for mem in list(state.short_term_memories):
            if mem.content.startswith("主人刚才说："):
                continue
            if mem.importance >= 0.75:
                long_mem = Memory(
                    content=mem.content,
                    importance=max(mem.importance, 0.7),
                    category=mem.category,
                    kind=MemoryKind.LONG_TERM,
                    metadata=mem.metadata,
                )
                promoted.append(long_mem)
                self.save_memory(long_mem)
        if promoted:
            promoted_contents = {mem.content for mem in promoted}
            state.short_term_memories = [mem for mem in state.short_term_memories if mem.content not in promoted_contents]
            state.long_term_memories.extend(promoted)
            state.long_term_memories.sort(key=lambda m: (m.importance, m.timestamp), reverse=True)
            state.long_term_memories = state.long_term_memories[:120]
