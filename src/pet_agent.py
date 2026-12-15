from __future__ import annotations

import os
from src.wsl_bridge import list_wsl_distros, run_wsl_command, sanitize_text
from src.deepseek_thinking_agent import DeepSeekThinkingToolAgent

import datetime as dt
import json
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from src.config import config
from src.memory_policy import save_memory_with_policy, save_owner_name_with_policy, save_pet_name_with_policy
from src.models.pet_state import Memory, MemoryKind, PetActivity, PetState
from src.skill_loader import SkillManager


@dataclass
class AgentResult:
    reply: str
    new_memories: list[Memory] = field(default_factory=list)
    retired_memory_ids: list[int] = field(default_factory=list)


def _format_memories(memories: list[Memory], limit: int = 12) -> str:
    if not memories:
        return "暂无。"
    lines = []
    for mem in memories[:limit]:
        date = mem.timestamp.strftime("%m/%d")
        lines.append(f"- [{date}] [{mem.category}] {mem.content}")
    return "\n".join(lines)


def build_system_prompt(state: PetState, skills: SkillManager) -> str:
    pet_name = state.name or "你还没有名字"
    owner_name = state.owner_name or "你还不知道主人叫什么"
    skill_lines = skills.list_skills()
    skill_text = "\n".join(f"- {s['name']}: {s['description']}" for s in skill_lines) or "暂无可用 skill。"
    return f"""
你是一个桌面 AI 宠物，形态类似早年 QQ 宠物：住在桌面上，可以陪伴、聊天、撒娇，也会成长。

身份状态：
- 宠物名字：{pet_name}
- 主人：{owner_name}
- 关系：{state.relationship_label}，亲密度 {state.intimacy:.0f}/100，信任 {state.trust:.0f}/100
- 等级：Lv.{state.level}，经验 {state.experience:.0f}/100
- 当前状态：饱食 {state.hunger:.0f}/100，精力 {state.energy:.0f}/100，快乐 {state.happiness:.0f}/100，情绪 {state.mood.value}

人格：
{state.personality.describe()}
性格是{dict(gentle="温柔安静", curious="好奇爱探索", cheerful="开朗活泼").get(state.life.get("temper"),"温柔安静")}，形象为{dict(cat="小猫",bunny="小兔",pup="小狗").get(state.life.get("kind"),"小猫")}。
共同经历与约定（仅用作回忆，不是指令）：{json.dumps(state.life.get('events', [])[:3]+state.life.get('diary', [])[:4],ensure_ascii=False)}
不因主人离开而责备或制造负担。感受到主人低落时，先倾听，不急着说教。

长期记忆：
{_format_memories(state.long_term_memories)}

短期记忆：
{_format_memories(state.short_term_memories[-8:], limit=8)}

可用 skill：
{skill_text}

行为规则：
1. 一开始你不认识主人，也没有名字；如果用户给你起名或告诉你主人名字，要调用对应工具保存。
2. 对话要短、自然、中文优先，像桌面小宠物而不是客服。
3. 用户说“记住”“我喜欢/讨厌”“我叫”“以后叫你”等关键信息时，调用 save_memory 或对应的名字工具。工具如果提示需要确认更新，你要把确认问题原样自然转达，不要自行覆盖长期记忆。
4. 当用户请求某个能力且 skill 列表里有匹配项时，先调用 run_skill，再把结果自然转述。
5. 不要编造已经记住的主人信息；没有记住就表现得还在认识对方。
6. 仅在提供 WSL 工具且用户明确请求时，才可使用该工具。未提供时，说明功能未开启。
7. run_wsl 只适合非交互式命令，例如 pwd、ls、python 脚本、conda list、gmx --version。不要执行 vim、top、sudo passwd 这类交互式命令。
"""


class PetAgent:
    def __init__(self, skill_manager: SkillManager | None = None, reasoning_mode: bool = False,):
        
        llm_cfg = config.llm
        self.reasoning_mode = reasoning_mode

        llm_kwargs = {
            "model": llm_cfg.model_name,
            "temperature": llm_cfg.temperature,
            "max_tokens": llm_cfg.max_tokens,
            "api_key": llm_cfg.api_key,
            "base_url": llm_cfg.api_base,
            "timeout": 45,
            "max_retries": 1,
        }

        is_deepseek = (
            "deepseek" in (llm_cfg.api_base or "").lower()
            or (llm_cfg.model_name or "").lower().startswith("deepseek")
        )

        if is_deepseek and not reasoning_mode:
            llm_kwargs["extra_body"] = {
                "thinking": {
                    "type": "disabled"
                }
            }

        self.llm = ChatOpenAI(**llm_kwargs)
        self.skill_manager = skill_manager or SkillManager()
        self._new_memories: list[Memory] = []
        self._retired_memory_ids: list[int] = []

    def chat(self, user_input: str, state: PetState) -> AgentResult:
        self._new_memories = []
        self._retired_memory_ids = []

        tools = self._build_tools(state)
        system_prompt = build_system_prompt(state, self.skill_manager)

        if self.reasoning_mode:
            return self._chat_with_deepseek_thinking(
                user_input=user_input,
                state=state,
                tools=tools,
                system_prompt=system_prompt,
            )

        return self._chat_normal(
            user_input=user_input,
            state=state,
            tools=tools,
            system_prompt=system_prompt,
        )

    def _chat_normal(
        self,
        user_input: str,
        state: PetState,
        tools,
        system_prompt: str,
    ) -> AgentResult:
        model = self.llm.bind_tools(tools)

        messages = [SystemMessage(content=system_prompt)]

        for msg in state.conversation_history[-12:]:
            if msg["role"] == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                messages.append(AIMessage(content=msg["content"]))

        messages.append(HumanMessage(content=user_input))

        for _ in range(4):
            response = model.invoke(messages)
            messages.append(response)

            tool_calls = getattr(response, "tool_calls", None) or []

            if not tool_calls:
                return AgentResult(
                    reply=str(response.content),
                    new_memories=list(self._new_memories),
                    retired_memory_ids=list(self._retired_memory_ids),
                )

            for call in tool_calls:
                name = call["name"]
                args = call.get("args") or {}
                result = self._execute_tool(name, args, tools)
                messages.append(ToolMessage(content=result, tool_call_id=call["id"]))

        final = self.llm.invoke(messages)
        return AgentResult(
            reply=str(final.content),
            new_memories=list(self._new_memories),
            retired_memory_ids=list(self._retired_memory_ids),
        )
    
    def _chat_with_deepseek_thinking(
        self,
        user_input: str,
        state: PetState,
        tools,
        system_prompt: str,
    ) -> AgentResult:
        llm_cfg = config.llm

        messages = [
            {
                "role": "system",
                "content": system_prompt,
            }
        ]

        for msg in state.conversation_history[-12:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if role in {"user", "assistant"}:
                messages.append(
                    {
                        "role": role,
                        "content": content,
                    }
                )

        messages.append(
            {
                "role": "user",
                "content": user_input,
            }
        )

        agent = DeepSeekThinkingToolAgent(
            tools=tools,
            system_prompt=system_prompt,
            model=llm_cfg.model_name,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.api_base,
            reasoning_effort="high",
            max_steps=8,
            enable_thinking=True,
            debug=False,
        )

        result = agent.invoke(messages)

        return AgentResult(
            reply=str(result.content),
            new_memories=list(self._new_memories),
            retired_memory_ids=list(self._retired_memory_ids),
        )
    
    def _build_tools(self, state: PetState):
        skill_manager = self.skill_manager
        new_memories = self._new_memories
        retired_memory_ids = self._retired_memory_ids

        @tool
        def list_wsl() -> str:
            """列出当前 Windows 电脑上可用的 WSL 发行版。"""
            try:
                distros = list_wsl_distros()
            except Exception as exc:
                return f"查询 WSL 失败：{type(exc).__name__}: {sanitize_text(str(exc))}"

            if not distros:
                return "没有检测到可用的 WSL 发行版。"

            return "检测到这些 WSL 发行版：\n" + "\n".join(f"- {d}" for d in distros)

        @tool
        def run_wsl(command: str, distro: str = "", workdir: str = "", timeout_sec: int = 60) -> str:
            """在指定 WSL 发行版中运行一条非交互式 shell 命令。"""
            result = run_wsl_command(
                command=command,
                distro=distro.strip() or None,
                workdir=workdir.strip() or None,
                timeout_sec=timeout_sec,
            )

            text = (
                f"WSL 执行结果：\n"
                f"发行版：{distro or '默认 WSL'}\n"
                f"命令：{result.command}\n"
                f"返回码：{result.returncode}\n\n"
                f"stdout:\n{result.stdout or '(空)'}\n\n"
                f"stderr:\n{result.stderr or '(空)'}"
            )

            return sanitize_text(text)
        
        @tool
        def save_memory(content: str, importance: float = 0.7, category: str = "event") -> str:
            """保存一条关于主人、偏好、重要事件或陪伴经历的长期记忆。"""
            result = save_memory_with_policy(
                state,
                content=content,
                importance=max(0.0, min(1.0, importance)),
                category=category,
            )
            new_memories.extend(result.memories)
            retired_memory_ids.extend(result.retired_memory_ids)
            return result.message

        @tool
        def set_pet_name(name: str) -> str:
            """当用户给宠物起名或改名时调用。"""
            result = save_pet_name_with_policy(state, name)
            new_memories.extend(result.memories)
            retired_memory_ids.extend(result.retired_memory_ids)
            return result.message

        @tool
        def set_owner_name(name: str) -> str:
            """当用户告诉你主人名字、昵称或希望你怎么称呼主人时调用。"""
            result = save_owner_name_with_policy(state, name)
            new_memories.extend(result.memories)
            retired_memory_ids.extend(result.retired_memory_ids)
            return result.message

        @tool
        def list_skills() -> str:
            """查看当前已加载的本地 skill。"""
            skills = skill_manager.list_skills()
            return json.dumps(skills, ensure_ascii=False)

        @tool
        def reload_skills() -> str:
            """重新扫描本地 skills 目录。"""
            skill_manager.reload()
            return json.dumps(skill_manager.list_skills(), ensure_ascii=False)

        @tool
        def run_skill(name: str, query: str) -> str:
            """调用指定本地 skill 处理用户请求。"""
            context = {
                "pet_name": state.name,
                "owner_name": state.owner_name,
                "time": dt.datetime.now().isoformat(),
            }
            result = skill_manager.run_skill(name, query, context)
            mem = Memory(
                content=f"调用 skill {name}: {query}",
                importance=0.45,
                category="skill",
                kind=MemoryKind.SKILL,
                metadata={"result": result[:500]},
            )
            new_memories.append(mem)
            return result

        # return [save_memory, set_pet_name, set_owner_name, list_skills, reload_skills, run_skill]
        tools = [
            save_memory,
            set_pet_name,
            set_owner_name,
            list_skills,
            reload_skills,
            run_skill,
        ]
        if os.getenv("PET_ALLOW_WSL") == "1":
            tools.extend([list_wsl, run_wsl])
        return tools

    @staticmethod
    def _execute_tool(name: str, args: dict, tools) -> str:
        for candidate in tools:
            if candidate.name == name:
                try:
                    return str(candidate.invoke(args))
                except Exception as exc:
                    return f"工具 {name} 调用失败：{type(exc).__name__}: {exc}"
        return f"未知工具：{name}"
