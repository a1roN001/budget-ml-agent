from agent.tools.base import Tool, ToolRegistry, ToolResult
from agent.tools.docx_tools import (
    append_docx_tool,
    create_docx_tool,
    read_docx_tool,
)
from agent.tools.nlp import  nlp_preprocess_tool
from agent.tools.coding_tools import list_files_tool, read_file_tool, write_file_tool, edit_file_tool

def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(nlp_preprocess_tool)
    registry.register(read_docx_tool)
    registry.register(create_docx_tool)
    registry.register(append_docx_tool)
    registry.register(list_files_tool)
    registry.register(read_file_tool)
    registry.register(write_file_tool)
    registry.register(edit_file_tool)

    return registry
