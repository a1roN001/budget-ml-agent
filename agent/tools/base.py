from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional, Type
from pydantic import BaseModel, ValidationError

_audit_logger = logging.getLogger("tools.audit")


@dataclass
class ToolResult:
    """Единый сериализуемый формат ответа любого инструмента."""
    success: bool
    tool_name: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "tool_name": self.tool_name,
            "data": self.data,
            "error": self.error,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


@dataclass
class Tool:
    """Абстракция инструмента: метаданные + схема входа + функция."""
    name: str
    description: str
    input_schema: Type[BaseModel]
    func: Callable[..., Dict[str, Any]]

    def to_llm_schema(self) -> Dict[str, Any]:
        """Генерирует схему в формате OpenAI/DeepSeek function calling."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema.model_json_schema(),
            },
        }


class ToolRegistry:
    """Реестр для безопасной регистрации, валидации и вызова инструментов."""

    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def list_tools(self) -> list[Dict[str, Any]]:
        """Возвращает описания всех зарегистрированных тулов для LLM."""
        return [tool.to_llm_schema() for tool in self._tools.values()]

    def _record_audit(
        self,
        tool_name: str,
        result: Optional[Dict[str, Any]],
        status: str,
    ) -> None:
        audit_meta = (result or {}).get("audit") or {}
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": tool_name,
            "status": status,
            **audit_meta,  
        }
        _audit_logger.info(json.dumps(payload, ensure_ascii=False))

    def execute(self, name: str, arguments: Dict[str, Any]) -> ToolResult:
        """Валидирует аргументы и безопасно запускает инструмент."""
        tool = self.get(name)
        if not tool:
            self._record_audit(name, None, "not_found")
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Tool '{name}' not found in registry.",
            )

        try:
            validated_args = tool.input_schema(**arguments)
        except ValidationError as exc:
            self._record_audit(name, None, "validation_error")
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Invalid arguments: {exc.errors()}",
            )
        except TypeError as exc:
            self._record_audit(name, None, "type_error")
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Argument type error: {str(exc)}",
            )

        raw_result: Optional[Dict[str, Any]] = None
        try:
            raw_result = tool.func(**validated_args.model_dump())
            json.dumps(raw_result, ensure_ascii=False)
            self._record_audit(name, raw_result, "success")
            return ToolResult(
                success=True,
                tool_name=name,
                data=raw_result,
            )
        except Exception as exc:
            self._record_audit(name, raw_result, "error")
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Execution error: {str(exc)}",
            )
