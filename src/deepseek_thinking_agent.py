"""
DeepSeek thinking-mode tool-call agent loop.

特点：
1. 工具仍然使用 LangChain 的 @tool / BaseTool 定义；
2. 模型调用使用 OpenAI SDK 的 OpenAI-compatible 模式；
3. 手写 agent loop，完整保留并回传 DeepSeek 的 reasoning_content；
4. 解决 LangChain create_agent + ChatOpenAI 在 thinking tool-call 下丢失 reasoning_content 的问题。

使用示例见文件底部。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from openai import OpenAI
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool


MessageDict = Dict[str, Any]


@dataclass
class AgentResult:
    """Agent 最终返回结果。"""

    content: str
    messages: List[MessageDict]
    steps: int
    stopped_by: str


class DeepSeekThinkingToolAgent:
    """
    支持 DeepSeek thinking mode + tool call 的轻量 Agent。

    核心逻辑：
    - 第一次请求模型；
    - 如果模型返回 tool_calls，则执行工具；
    - 把 assistant message 原样加入 messages，尤其是 reasoning_content；
    - 把 tool 结果加入 messages；
    - 再次请求模型，直到模型不再调用工具。
    """

    def __init__(
        self,
        tools: Sequence[BaseTool],
        system_prompt: str = "你是一个乐于助人的助手。",
        model: str = "deepseek-v4-pro",
        api_key: Optional[str] = None,
        base_url: str = "https://api.deepseek.com",
        reasoning_effort: Optional[str] = "high",
        max_steps: int = 8,
        timeout: Optional[float] = 60.0,
        enable_thinking: bool = True,
        debug: bool = False,
    ) -> None:
        self.tools = list(tools)
        self.system_prompt = system_prompt
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.max_steps = max_steps
        self.enable_thinking = enable_thinking
        self.debug = debug

        self.client = OpenAI(
            api_key=api_key or os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY"),
            base_url=base_url,
            timeout=timeout,
        )

        self.openai_tools = [convert_to_openai_tool(t) for t in self.tools]
        self.tool_map = {t.name: t for t in self.tools}

    # ---------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------

    def invoke(
        self,
        user_input: Union[str, List[MessageDict]],
        *,
        max_steps: Optional[int] = None,
    ) -> AgentResult:
        """
        执行一次 agent 调用。

        参数：
            user_input:
                - str: 普通用户输入；
                - List[dict]: 已有 messages，可用于多轮对话。
            max_steps:
                最大工具调用轮数，默认使用 self.max_steps。

        返回：
            AgentResult
        """

        messages = self._init_messages(user_input)
        limit = max_steps or self.max_steps

        for step in range(1, limit + 1):
            response = self._call_model(messages)
            assistant_message = response.choices[0].message

            assistant_dict = self._assistant_message_to_dict(assistant_message)
            messages.append(assistant_dict)

            tool_calls = getattr(assistant_message, "tool_calls", None) or []

            if self.debug:
                print(f"\n[DEBUG] step={step}")
                print(f"[DEBUG] has_tool_calls={bool(tool_calls)}")
                print(f"[DEBUG] assistant_content={getattr(assistant_message, 'content', None)!r}")

            if not tool_calls:
                return AgentResult(
                    content=getattr(assistant_message, "content", "") or "",
                    messages=messages,
                    steps=step,
                    stopped_by="final_answer",
                )

            tool_messages = self._execute_tool_calls(tool_calls)
            messages.extend(tool_messages)

        return AgentResult(
            content="达到最大工具调用轮数，未得到最终回答。",
            messages=messages,
            steps=limit,
            stopped_by="max_steps",
        )

    # ---------------------------------------------------------------------
    # Model call
    # ---------------------------------------------------------------------

    def _call_model(self, messages: List[MessageDict]) -> Any:
        """
        调用 DeepSeek OpenAI-compatible chat completions API。

        注意：
        - thinking 模式下不建议传 temperature；
        - DeepSeek thinking + tool-call 的关键是 messages 里必须保留 reasoning_content。
        """

        extra_body: Dict[str, Any] = {
            "thinking": {
                "type": "enabled" if self.enable_thinking else "disabled"
            }
        }

        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
        }

        if self.openai_tools:
            kwargs["tools"] = self.openai_tools
            kwargs["tool_choice"] = "auto"

        if self.reasoning_effort is not None:
            kwargs["reasoning_effort"] = self.reasoning_effort

        kwargs["extra_body"] = extra_body

        return self.client.chat.completions.create(**kwargs)

    # ---------------------------------------------------------------------
    # Message conversion
    # ---------------------------------------------------------------------

    def _assistant_message_to_dict(self, message: Any) -> MessageDict:
        """
        把 OpenAI SDK 返回的 assistant message 转成可再次发送的 dict。

        最关键的是保留：
            reasoning_content
            tool_calls

        DeepSeek thinking + tool-call 报错的核心原因，通常就是这一项丢了：
            reasoning_content
        """

        data = self._model_to_dict(message)

        msg: MessageDict = {
            "role": data.get("role") or "assistant",
        }

        content = data.get("content", None)
        tool_calls = data.get("tool_calls", None)

        # assistant tool-call 消息可以没有 content，但最终回答一般有 content
        if content is not None:
            msg["content"] = content
        elif not tool_calls:
            msg["content"] = ""

        reasoning_content = self._extract_reasoning_content(message, data)
        if reasoning_content is not None:
            msg["reasoning_content"] = reasoning_content

        if tool_calls:
            msg["tool_calls"] = tool_calls

        return msg

    @staticmethod
    def _model_to_dict(obj: Any) -> Dict[str, Any]:
        """
        兼容 OpenAI SDK 的 Pydantic 对象、普通 dict、以及其他对象。
        """

        if isinstance(obj, dict):
            return obj

        if hasattr(obj, "model_dump"):
            return obj.model_dump(exclude_none=True)

        if hasattr(obj, "dict"):
            return obj.dict(exclude_none=True)

        result: Dict[str, Any] = {}

        for key in ["role", "content", "tool_calls", "reasoning_content"]:
            value = getattr(obj, key, None)
            if value is not None:
                result[key] = value

        return result

    @staticmethod
    def _extract_reasoning_content(message: Any, data: Dict[str, Any]) -> Optional[str]:
        """
        尽可能稳地从不同 SDK 返回结构中提取 reasoning_content。
        """

        if data.get("reasoning_content") is not None:
            return data["reasoning_content"]

        value = getattr(message, "reasoning_content", None)
        if value is not None:
            return value

        model_extra = getattr(message, "model_extra", None)
        if isinstance(model_extra, dict):
            value = model_extra.get("reasoning_content")
            if value is not None:
                return value

        return None

    # ---------------------------------------------------------------------
    # Tool execution
    # ---------------------------------------------------------------------

    def _execute_tool_calls(self, tool_calls: Sequence[Any]) -> List[MessageDict]:
        """
        执行模型返回的所有 tool_calls，并转换成 OpenAI-compatible tool messages。
        """

        tool_messages: List[MessageDict] = []

        for tool_call in tool_calls:
            tool_call_id, tool_name, raw_args = self._parse_tool_call(tool_call)

            if self.debug:
                print(f"[DEBUG] tool_call_id={tool_call_id}")
                print(f"[DEBUG] tool_name={tool_name}")
                print(f"[DEBUG] raw_args={raw_args}")

            try:
                tool_args = json.loads(raw_args) if raw_args else {}
                if not isinstance(tool_args, dict):
                    tool_args = {"input": tool_args}

                tool_result = self._run_one_tool(tool_name, tool_args)

            except Exception as exc:
                tool_result = f"工具执行失败：{type(exc).__name__}: {exc}"

            tool_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call_id,
                    "content": self._stringify_tool_result(tool_result),
                }
            )

        return tool_messages

    def _run_one_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> Any:
        """
        调用 LangChain 工具。
        """

        tool = self.tool_map.get(tool_name)

        if tool is None:
            available = ", ".join(self.tool_map.keys())
            return f"未找到工具：{tool_name}。当前可用工具：{available}"

        return tool.invoke(tool_args)

    @staticmethod
    def _parse_tool_call(tool_call: Any) -> Tuple[str, str, str]:
        """
        解析 OpenAI SDK 的 tool_call 对象或 dict。
        """

        if isinstance(tool_call, dict):
            tool_call_id = tool_call.get("id", "")
            function = tool_call.get("function", {}) or {}
            tool_name = function.get("name", "")
            raw_args = function.get("arguments", "{}") or "{}"
            return tool_call_id, tool_name, raw_args

        tool_call_id = getattr(tool_call, "id", "")

        function = getattr(tool_call, "function", None)
        if function is None:
            return tool_call_id, "", "{}"

        tool_name = getattr(function, "name", "")
        raw_args = getattr(function, "arguments", "{}") or "{}"

        return tool_call_id, tool_name, raw_args

    @staticmethod
    def _stringify_tool_result(result: Any) -> str:
        """
        工具结果转字符串。
        """

        if isinstance(result, str):
            return result

        try:
            return json.dumps(result, ensure_ascii=False, indent=2)
        except TypeError:
            return str(result)

    # ---------------------------------------------------------------------
    # Message init
    # ---------------------------------------------------------------------

    # def _init_messages(self, user_input: Union[str, List[MessageDict]]) -> List[MessageDict]:
    #     """
    #     初始化 messages。
    #     """
    #
    #     if isinstance(user_input, str):
    #         return [
    #             {
    #                 "role": "system",
    #                 "content": self.system_prompt,
    #             },
    #             {
    #                 "role": "user",
    #                 "content": user_input,
    #             },
    #         ]
    #
    #     messages = list(user_input)
    #
    #     if not messages:
    #         return [
    #             {
    #                 "role": "system",
    #                 "content": self.system_prompt,
    #             }
    #         ]
    #
    #     has_system = any(m.get("role") == "system" for m in messages)
    #     if not has_system:
    #         messages.insert(
    #             0,
    #             {
    #                 "role": "system",
    #                 "content": self.system_prompt,
    #             },
    #         )
    #
    #     return messages

    def _init_messages(self, user_input: Any) -> List[MessageDict]:
        """
        初始化 OpenAI-compatible messages。

        兼容输入格式：

        1. 字符串：
           agent.invoke("旧金山天气如何？")

        2. OpenAI-compatible messages 列表：
           agent.invoke([
               {"role": "user", "content": "旧金山天气如何？"}
           ])

        3. LangChain / LangGraph state 风格：
           agent.invoke({
               "messages": [
                   {"role": "user", "content": "旧金山天气如何？"}
               ]
           })

        4. 单条 message dict：
           agent.invoke({
               "role": "user",
               "content": "旧金山天气如何？"
           })

        5. LangChain message 对象：
           HumanMessage / AIMessage / SystemMessage / ToolMessage 等。

        重要：
        - 会尽量保留 reasoning_content；
        - 会尽量保留 tool_calls；
        - 会尽量保留 tool_call_id；
        - 输出最终统一为 DeepSeek OpenAI-compatible API 可直接接收的 List[dict]。
        """

        # ------------------------------------------------------------
        # 1. 字符串输入
        # ------------------------------------------------------------
        if isinstance(user_input, str):
            messages: List[MessageDict] = [
                {
                    "role": "system",
                    "content": self.system_prompt,
                },
                {
                    "role": "user",
                    "content": user_input,
                },
            ]
            return messages

        # ------------------------------------------------------------
        # 2. LangGraph / LangChain state dict 输入
        #    例如：{"messages": [...]}
        # ------------------------------------------------------------
        if isinstance(user_input, dict):
            if "messages" in user_input:
                raw_messages = user_input["messages"]

                if not isinstance(raw_messages, list):
                    raise TypeError(
                        "当输入为 dict 且包含 'messages' 字段时，"
                        "'messages' 的值必须是 List[dict] 或 List[BaseMessage]。"
                    )

                messages = [
                    self._coerce_message_to_openai_dict(m)
                    for m in raw_messages
                ]

            elif "role" in user_input or "type" in user_input:
                messages = [
                    self._coerce_message_to_openai_dict(user_input)
                ]

            elif "content" in user_input:
                # 兼容 {"content": "..."} 这种简写，默认视为 user message
                messages = [
                    {
                        "role": "user",
                        "content": str(user_input["content"]),
                    }
                ]

            else:
                raise TypeError(
                    "dict 输入格式不正确。支持以下格式：\n"
                    "1. {'messages': [{'role': 'user', 'content': '...'}]}\n"
                    "2. {'role': 'user', 'content': '...'}\n"
                    "3. {'content': '...'}"
                )

        # ------------------------------------------------------------
        # 3. messages list 输入
        # ------------------------------------------------------------
        elif isinstance(user_input, list):
            messages = [
                self._coerce_message_to_openai_dict(m)
                for m in user_input
            ]

        # ------------------------------------------------------------
        # 4. 单个 LangChain message 对象
        # ------------------------------------------------------------
        elif self._looks_like_langchain_message(user_input):
            messages = [
                self._coerce_message_to_openai_dict(user_input)
            ]

        else:
            raise TypeError(
                f"不支持的输入类型：{type(user_input)}。\n"
                "请传入 str、List[dict]、List[BaseMessage]、"
                "{'messages': List[...] }，或者单条 message。"
            )

        # ------------------------------------------------------------
        # 5. 空 messages 兜底
        # ------------------------------------------------------------
        if not messages:
            return [
                {
                    "role": "system",
                    "content": self.system_prompt,
                }
            ]

        # ------------------------------------------------------------
        # 6. 如果没有 system message，自动补一个
        # ------------------------------------------------------------
        has_system = any(
            m.get("role") == "system"
            for m in messages
        )

        if not has_system and self.system_prompt:
            messages.insert(
                0,
                {
                    "role": "system",
                    "content": self.system_prompt,
                },
            )

        # ------------------------------------------------------------
        # 7. 最后清洗一遍，去掉 None，保留 DeepSeek 需要的字段
        # ------------------------------------------------------------
        messages = [
            self._clean_openai_message(m)
            for m in messages
        ]

        return messages

    def _coerce_message_to_openai_dict(self, message: Any) -> MessageDict:
        """
        把不同来源的 message 统一转换为 OpenAI-compatible dict。

        支持：
        - OpenAI-style dict
        - LangChain BaseMessage
        - 其他带 role/type/content 属性的对象
        """

        # ------------------------------------------------------------
        # 1. 已经是 dict
        # ------------------------------------------------------------
        if isinstance(message, dict):
            msg = dict(message)

            # LangChain 有时使用 type，而 OpenAI 使用 role
            if "role" not in msg and "type" in msg:
                msg["role"] = self._normalize_role(msg["type"])

            if "role" not in msg:
                msg["role"] = "user"

            msg["role"] = self._normalize_role(msg["role"])

            if "content" not in msg:
                # assistant tool-call message 允许没有 content
                if msg.get("role") == "assistant" and msg.get("tool_calls"):
                    pass
                else:
                    msg["content"] = ""

            return self._clean_openai_message(msg)

        # ------------------------------------------------------------
        # 2. LangChain message 对象
        # ------------------------------------------------------------
        if self._looks_like_langchain_message(message):
            return self._langchain_message_to_openai_dict(message)

        # ------------------------------------------------------------
        # 3. 其他对象兜底
        # ------------------------------------------------------------
        if hasattr(message, "model_dump"):
            data = message.model_dump(exclude_none=True)
            return self._coerce_message_to_openai_dict(data)

        if hasattr(message, "dict"):
            data = message.dict(exclude_none=True)
            return self._coerce_message_to_openai_dict(data)

        raise TypeError(
            f"无法转换 message 类型：{type(message)}。"
            "请传入 dict 或 LangChain BaseMessage。"
        )

    def _langchain_message_to_openai_dict(self, message: Any) -> MessageDict:
        """
        LangChain BaseMessage -> OpenAI-compatible dict。

        尽量保留：
        - content
        - reasoning_content
        - tool_calls
        - tool_call_id
        - name
        """

        msg_type = getattr(message, "type", None)
        role = getattr(message, "role", None)

        role = self._normalize_role(role or msg_type)

        content = getattr(message, "content", "")
        additional_kwargs = getattr(message, "additional_kwargs", {}) or {}
        response_metadata = getattr(message, "response_metadata", {}) or {}

        result: MessageDict = {
            "role": role,
        }

        # assistant tool-call message 可以没有 content
        if content is not None:
            result["content"] = content
        elif role != "assistant":
            result["content"] = ""

        # name 可选保留
        name = getattr(message, "name", None)
        if name:
            result["name"] = name

        # ToolMessage 需要 tool_call_id
        tool_call_id = getattr(message, "tool_call_id", None)
        if tool_call_id:
            result["tool_call_id"] = tool_call_id

        # ------------------------------------------------------------
        # reasoning_content：DeepSeek thinking mode 的关键字段
        # ------------------------------------------------------------
        reasoning_content = None

        if "reasoning_content" in additional_kwargs:
            reasoning_content = additional_kwargs["reasoning_content"]

        elif "reasoning_content" in response_metadata:
            reasoning_content = response_metadata["reasoning_content"]

        elif hasattr(message, "reasoning_content"):
            reasoning_content = getattr(message, "reasoning_content")

        if reasoning_content is not None:
            result["reasoning_content"] = reasoning_content

        # ------------------------------------------------------------
        # tool_calls：优先从 additional_kwargs 取 OpenAI 原始格式
        # ------------------------------------------------------------
        tool_calls = None

        if "tool_calls" in additional_kwargs:
            tool_calls = additional_kwargs["tool_calls"]

        elif hasattr(message, "tool_calls"):
            tool_calls = getattr(message, "tool_calls")

        if tool_calls:
            result["tool_calls"] = self._normalize_tool_calls(tool_calls)

            # assistant tool-call message 的 content 可以为空字符串
            if "content" not in result:
                result["content"] = ""

        return self._clean_openai_message(result)

    @staticmethod
    def _looks_like_langchain_message(obj: Any) -> bool:
        """
        判断对象是否像 LangChain BaseMessage。

        不强制 import BaseMessage，避免版本差异导致兼容问题。
        """

        if obj is None:
            return False

        if isinstance(obj, dict):
            return False

        has_content = hasattr(obj, "content")
        has_type_or_role = hasattr(obj, "type") or hasattr(obj, "role")

        return has_content and has_type_or_role

    @staticmethod
    def _normalize_role(role: Any) -> str:
        """
        LangChain message type / role -> OpenAI role。
        """

        if role is None:
            return "user"

        role = str(role).lower()

        mapping = {
            "human": "user",
            "user": "user",

            "ai": "assistant",
            "assistant": "assistant",

            "system": "system",

            "tool": "tool",
            "function": "tool",

            "chat": "user",
        }

        return mapping.get(role, role)

    def _normalize_tool_calls(self, tool_calls: Any) -> List[Dict[str, Any]]:
        """
        把不同格式的 tool_calls 统一成 OpenAI-compatible tool_calls。

        OpenAI/DeepSeek 期望格式大致为：
        [
            {
                "id": "...",
                "type": "function",
                "function": {
                    "name": "...",
                    "arguments": "{...}"
                }
            }
        ]
        """

        normalized: List[Dict[str, Any]] = []

        if not isinstance(tool_calls, list):
            tool_calls = [tool_calls]

        for tc in tool_calls:
            # --------------------------------------------------------
            # 1. dict 格式
            # --------------------------------------------------------
            if isinstance(tc, dict):
                item = dict(tc)

                # 已经是 OpenAI 格式
                if "function" in item:
                    if "type" not in item:
                        item["type"] = "function"

                    function = item.get("function") or {}

                    if isinstance(function, dict):
                        args = function.get("arguments", "{}")
                        if not isinstance(args, str):
                            function["arguments"] = json.dumps(
                                args,
                                ensure_ascii=False,
                            )
                        item["function"] = function

                    normalized.append(item)
                    continue

                # LangChain tool_call 格式通常是：
                # {"name": "...", "args": {...}, "id": "...", "type": "tool_call"}
                name = item.get("name")
                args = item.get("args", {})
                call_id = item.get("id", "")

                if name:
                    normalized.append(
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(
                                    args,
                                    ensure_ascii=False,
                                ),
                            },
                        }
                    )

                continue

            # --------------------------------------------------------
            # 2. OpenAI SDK 对象格式
            # --------------------------------------------------------
            if hasattr(tc, "model_dump"):
                data = tc.model_dump(exclude_none=True)
                normalized.extend(self._normalize_tool_calls(data))
                continue

            if hasattr(tc, "dict"):
                data = tc.dict(exclude_none=True)
                normalized.extend(self._normalize_tool_calls(data))
                continue

            # --------------------------------------------------------
            # 3. 普通对象属性兜底
            # --------------------------------------------------------
            call_id = getattr(tc, "id", "")
            function = getattr(tc, "function", None)

            if function is not None:
                name = getattr(function, "name", "")
                args = getattr(function, "arguments", "{}")

                if not isinstance(args, str):
                    args = json.dumps(args, ensure_ascii=False)

                normalized.append(
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": name,
                            "arguments": args,
                        },
                    }
                )

        return normalized

    @staticmethod
    def _clean_openai_message(message: MessageDict) -> MessageDict:
        """
        清洗 message：
        - 删除 None 字段；
        - 保留 DeepSeek thinking mode 需要的 reasoning_content；
        - 保留 tool_calls / tool_call_id；
        - 避免传入明显不该传给 API 的 Python 对象。
        """

        allowed_keys = {
            "role",
            "content",
            "name",
            "tool_calls",
            "tool_call_id",
            "reasoning_content",
        }

        cleaned: MessageDict = {}

        for key, value in message.items():
            if key not in allowed_keys:
                continue

            if value is None:
                continue

            cleaned[key] = value

        role = cleaned.get("role")

        # 非 assistant tool-call message，尽量保证 content 存在
        if "content" not in cleaned:
            if role == "assistant" and cleaned.get("tool_calls"):
                cleaned["content"] = ""
            elif role == "tool":
                cleaned["content"] = ""
            else:
                cleaned["content"] = ""

        return cleaned
# -------------------------------------------------------------------------
# 示例：这个部分可以删掉
# -------------------------------------------------------------------------

if __name__ == "__main__":
    from langchain_core.tools import tool

    @tool
    def get_weather(city: str) -> str:
        """获取指定城市的天气"""
        return f"{city} 总是阳光明媚！"

    agent = DeepSeekThinkingToolAgent(
        tools=[get_weather],
        system_prompt="你是一个乐于助人的助手。需要查询天气时，请调用工具。",
        model="deepseek-v4-pro",
        reasoning_effort="high",
        enable_thinking=True,
        debug=True,
    )

    result = agent.invoke("旧金山天气如何？")

    print("\n========== FINAL ANSWER ==========")
    print(result.content)