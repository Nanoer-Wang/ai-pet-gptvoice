from __future__ import annotations

import importlib.util
import json
import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from src.config import DATA_DIR


@dataclass
class Skill:
    name: str
    description: str
    path: Path
    handler: Callable[[str, dict[str, Any]], str] | None = None

    def run(self, query: str, context: dict[str, Any]) -> str:
        if self.handler is None:
            return f"skill {self.name} 只有说明，没有可执行入口。"
        return str(self.handler(query, context))


class SkillManager:
    def __init__(self, skill_dirs: list[Path] | None = None):
        self.skill_dirs = skill_dirs or [DATA_DIR / "skills", Path.cwd() / "skills"]
        self.skills: dict[str, Skill] = {}
        self.reload()

    def reload(self) -> None:
        self.skills.clear()
        for root in self.skill_dirs:
            if not root.exists():
                root.mkdir(parents=True, exist_ok=True)
            for item in root.iterdir():
                try:
                    skill = self._load_skill(item)
                except Exception:
                    continue
                if skill:
                    self.skills[skill.name] = skill

    def list_skills(self) -> list[dict[str, str]]:
        return [
            {"name": skill.name, "description": skill.description, "path": str(skill.path)}
            for skill in sorted(self.skills.values(), key=lambda s: s.name)
        ]

    def run_skill(self, name: str, query: str, context: dict[str, Any] | None = None) -> str:
        skill = self.skills.get(name)
        if not skill:
            available = ", ".join(self.skills) or "无"
            return f"未找到 skill：{name}。当前可用：{available}"
        return skill.run(query, context or {})

    def _load_skill(self, path: Path) -> Skill | None:
        if path.is_dir():
            manifest = path / "skill.json"
            module = path / "skill.py"
            if manifest.exists():
                return self._load_manifest_skill(manifest, module if module.exists() else None)
            if module.exists():
                return self._load_python_skill(module)
            return None
        if path.suffix == ".py":
            return self._load_python_skill(path)
        if path.name == "skill.json":
            return self._load_manifest_skill(path, None)
        return None

    def _load_manifest_skill(self, manifest_path: Path, module_path: Path | None) -> Skill:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        handler = self._load_handler(module_path) if module_path else None
        return Skill(
            name=str(data["name"]),
            description=str(data.get("description", "")),
            path=manifest_path.parent,
            handler=handler,
        )

    def _load_python_skill(self, module_path: Path) -> Skill:
        module = self._load_module(module_path)
        meta = getattr(module, "SKILL", {}) or {}
        name = str(meta.get("name") or module_path.stem)
        description = str(meta.get("description") or getattr(module, "__doc__", "") or "")
        handler = self._handler_from_module(module)
        return Skill(name=name, description=description, path=module_path, handler=handler)

    def _load_handler(self, module_path: Path | None) -> Callable[[str, dict[str, Any]], str] | None:
        if not module_path:
            return None
        return self._handler_from_module(self._load_module(module_path))

    @staticmethod
    def _load_module(module_path: Path):
        module_name = f"ai_pet_skill_{module_path.stem}_{abs(hash(module_path))}"
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load skill module: {module_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def _handler_from_module(module) -> Callable[[str, dict[str, Any]], str] | None:
        handler = getattr(module, "run", None) or getattr(module, "execute", None)
        if not callable(handler):
            return None

        signature = inspect.signature(handler)
        try:
            signature.bind("", {})
        except TypeError:
            signature.bind("")
            return lambda query, context: handler(query)

        def wrapped(query: str, context: dict[str, Any]) -> str:
            return handler(query, context)

        return wrapped
