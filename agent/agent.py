import json
import time
from datetime import datetime, timezone
from typing import Any, Optional, Protocol

from .tools import ToolRegistry
from .usage import SessionTracker, UsageRecord, calculate_cost, log_usage


class ChatProvider(Protocol):
    def chat_completion(
        self,
        messages: list[dict],
        model: str,
        tools: list[dict] | None = None,
    ) -> Any:
        ...


DEFAULT_SYSTEM_PROMPT = (
    "You are a concise, helpful assistant. "
    "Answer briefly and stay on topic. "
    "Don't answer with markdown, use regular text."
)


class Agent:
    """In-memory conversational agent with tool-calling support."""

    def __init__(
        self,
        provider: ChatProvider,
        model: str,
        max_history_messages: int,
        tool_registry: Optional[ToolRegistry] = None,
        system_prompt: Optional[str] = None,
        max_tool_iterations: int = 5,
    ):
        if max_history_messages < 0:
            raise ValueError("max_history_messages must be non-negative")

        self.provider = provider
        self.model = model
        self.max_history_messages = max_history_messages
        self.system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT
        self.messages: list[dict] = []
        self.tracker = SessionTracker()
        self.tool_registry = tool_registry
        self.max_tool_iterations = max_tool_iterations

    def _trimmed_history(self) -> list[dict]:
        if self.max_history_messages == 0:
            return []
        # Важно: не обрезаем историю посередине пары assistant(tool_calls) -> tool
        trimmed = self.messages[-self.max_history_messages:]
        while trimmed and trimmed[0].get("role") == "tool":
            trimmed = trimmed[1:]
        return trimmed

    def _payload_messages(self) -> list[dict]:
        return [
            {"role": "system", "content": self.system_prompt}
        ] + self._trimmed_history()

    def _record_usage(self, response_obj: Any, latency_ms: float) -> None:
        usage = getattr(response_obj, "usage", None)
        p_tokens = getattr(usage, "prompt_tokens", 0) or 0
        c_tokens = getattr(usage, "completion_tokens", 0) or 0
        t_tokens = getattr(usage, "total_tokens", 0) or 0

        cost = calculate_cost(p_tokens, c_tokens)

        record = UsageRecord(
            timestamp=datetime.now(timezone.utc).isoformat(),
            model=self.model,
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            total_tokens=t_tokens,
            estimated_cost_usd=cost,
            latency_ms=round(latency_ms, 2),
        )
        log_usage(record)
        self.tracker.add_record(record)

    def send(self, user_text: str) -> str:
        # Запоминаем состояние истории до начала хода для чистого отката при ошибке
        initial_history_len = len(self.messages)
        self.messages.append({"role": "user", "content": user_text})

        tools_schema = self.tool_registry.list_tools() if self.tool_registry else None

        try:
            for _ in range(self.max_tool_iterations):
                start_time = time.time()
                response_obj = self.provider.chat_completion(
                    messages=self._payload_messages(),
                    model=self.model,
                    tools=tools_schema,
                )
                latency_ms = (time.time() - start_time) * 1000
                self._record_usage(response_obj, latency_ms)

                message = response_obj.choices[0].message
                tool_calls = getattr(message, "tool_calls", None)

                # Сохраняем ответ ассистента в историю в виде dict
                assistant_msg_dict = message.model_dump(exclude_none=True)
                self.messages.append(assistant_msg_dict)

                # Если вызовов инструментов нет — возвращаем финальный ответ
                if not tool_calls:
                    return message.content or ""

                # Если есть вызовы инструментов, но реестр не подключен
                if not self.tool_registry:
                    raise RuntimeError("Model requested tool call, but no ToolRegistry is configured.")

                # Выполняем каждый запрошенный инструмент
                for tool_call in tool_calls:
                    tool_name = tool_call.function.name
                    try:
                        tool_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        tool_args = {}

                    result = self.tool_registry.execute(tool_name, tool_args)

                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result.to_json(),
                    })

            raise RuntimeError(f"Agent exceeded max tool iterations ({self.max_tool_iterations}).")

        except Exception:
            # Откатываем все сообщения этого хода, чтобы не сломать историю
            del self.messages[initial_history_len:]
            raise

    def reset(self) -> None:
        self.messages.clear()

    def history(self) -> list[dict]:
        return [dict(message) for message in self.messages]
