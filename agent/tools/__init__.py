from agent.tools.base import Tool, ToolRegistry, ToolResult
from agent.tools.nlp import nlp_preprocess, nlp_preprocess_tool


def create_default_registry() -> ToolRegistry:
    """Создает реестр и регистрирует все стандартные инструменты."""
    registry = ToolRegistry()
    registry.register(nlp_preprocess_tool)
    return registry


__all__ = [
    "Tool",
    "ToolRegistry",
    "ToolResult",
    "nlp_preprocess",
    "nlp_preprocess_tool",
    "create_default_registry",
]
