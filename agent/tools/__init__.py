from agent.tools.base import Tool, ToolRegistry, ToolResult
from agent.tools.nlp import nlp_preprocess, nlp_preprocess_tool
from agent.tools.base import Tool, ToolRegistry, ToolResult
from agent.tools.docx_tools import (
    append_docx_tool,
    append_to_docx,
    create_docx,
    create_docx_tool,
    read_docx,
    read_docx_tool,
)
from agent.tools.nlp import nlp_preprocess, nlp_preprocess_tool

def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(nlp_preprocess_tool)
    registry.register(read_docx_tool)
    registry.register(create_docx_tool)
    registry.register(append_docx_tool)
    return registry

__all__ = [
    "Tool",
    "ToolRegistry",
    "ToolResult",
    "nlp_preprocess",
    "nlp_preprocess_tool",
    "create_default_registry",
]
