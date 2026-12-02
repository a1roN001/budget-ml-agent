from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Type
from pydantic import BaseModel, ValidationError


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

    def execute(self, name: str, arguments: Dict[str, Any]) -> ToolResult:
        """Валидирует аргументы и безопасно запускает инструмент."""
        tool = self.get(name)
        if not tool:
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Tool '{name}' not found in registry.",
            )

        # 1. Валидация входных аргументов по Pydantic-схеме
        try:
            validated_args = tool.input_schema(**arguments)
        except ValidationError as exc:
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Invalid arguments: {exc.errors()}",
            )
        except TypeError as exc:
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Argument type error: {str(exc)}",
            )

        # 2. Контролируемое выполнение без падения всего агента
        try:
            raw_result = tool.func(**validated_args.model_dump())
            # Проверка, что результат действительно сериализуется в JSON
            json.dumps(raw_result, ensure_ascii=False)
            return ToolResult(
                success=True,
                tool_name=name,
                data=raw_result,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=name,
                error=f"Execution error: {str(exc)}",
            )
