from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import docx
from pydantic import BaseModel, ConfigDict, Field

from agent.tools.base import Tool
from agent.tools.sandbox import (
    WORKSPACE_ROOT,
    SandboxViolation,
    resolve_workspace_path,
)


def _resolve_safe_docx_path(relative_path: str) -> Path:
    target = resolve_workspace_path(relative_path)

    if target.suffix.lower() != ".docx":
        raise SandboxViolation(f"Access denied: '{relative_path}' must have a .docx extension.")

    return target


# --- Схемы входных данных ---

class ReadDocxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(
        ...,
        description="Relative path to the .docx file inside workspace (e.g. 'report.docx').",
    )


class CreateDocxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(
        ...,
        description="Relative path for the new .docx file (e.g. 'notes/summary.docx').",
    )
    title: Optional[str] = Field(default=None, description="Optional document heading.")
    paragraphs: List[str] = Field(
        default_factory=list,
        description="List of text paragraphs to write into the document.",
    )


class AppendDocxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(..., description="Relative path to an existing .docx file inside workspace.")
    heading: Optional[str] = Field(default=None, description="Optional section subheading.")
    paragraphs: List[str] = Field(
        default_factory=list,
        description="List of paragraphs to append to the end of the document.",
    )


# --- Реализация функций ---

def read_docx(path: str) -> Dict[str, Any]:
    target = _resolve_safe_docx_path(path)

    if not target.exists():
        raise FileNotFoundError(f"File '{path}' does not exist in workspace.")

    doc = docx.Document(str(target))

    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    tables: List[List[List[str]]] = []
    for table in doc.tables:
        table_data = []
        for row in table.rows:
            table_data.append([cell.text.strip() for cell in row.cells])
        tables.append(table_data)

    rel_path = str(target.relative_to(WORKSPACE_ROOT))
    return {
        "path": rel_path,
        "paragraphs": paragraphs,
        "tables": tables,
        "paragraph_count": len(paragraphs),
        "table_count": len(tables),
        "audit": {
            "path": rel_path,
            "paragraph_count": len(paragraphs),
            "table_count": len(tables),
        },
    }


def create_docx(
    path: str,
    title: Optional[str] = None,
    paragraphs: Optional[List[str]] = None,
) -> Dict[str, Any]:
    target = _resolve_safe_docx_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    doc = docx.Document()

    if title and title.strip():
        doc.add_heading(title.strip(), level=1)

    written = 0
    for text in paragraphs or []:
        if text.strip():
            doc.add_paragraph(text.strip())
            written += 1

    doc.save(str(target))
    rel_path = str(target.relative_to(WORKSPACE_ROOT))

    return {
        "status": "created",
        "path": rel_path,
        "paragraphs_written": written,
        "audit": {"path": rel_path, "paragraphs_written": written},
    }


def append_to_docx(
    path: str,
    heading: Optional[str] = None,
    paragraphs: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Дописывает подзаголовок и новые абзацы в конец существующего .docx файла."""
    target = _resolve_safe_docx_path(path)

    if not target.exists():
        raise FileNotFoundError(f"Cannot append: file '{path}' does not exist.")

    doc = docx.Document(str(target))

    if heading and heading.strip():
        doc.add_heading(heading.strip(), level=2)

    appended = 0
    for text in paragraphs or []:
        if text.strip():
            doc.add_paragraph(text.strip())
            appended += 1

    doc.save(str(target))
    rel_path = str(target.relative_to(WORKSPACE_ROOT))

    return {
        "status": "appended",
        "path": rel_path,
        "paragraphs_appended": appended,
        "audit": {"path": rel_path, "paragraphs_appended": appended},
    }



read_docx_tool = Tool(
    name="read_docx",
    description="Read text paragraphs and tables from a .docx file in the workspace.",
    input_schema=ReadDocxInput,
    func=read_docx,
)

create_docx_tool = Tool(
    name="create_docx",
    description="Create a new .docx file in the workspace with an optional title and paragraphs.",
    input_schema=CreateDocxInput,
    func=create_docx,
)

append_docx_tool = Tool(
    name="append_to_docx",
    description="Append a subheading and new paragraphs to an existing .docx file in the workspace.",
    input_schema=AppendDocxInput,
    func=append_to_docx,
)
