from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import docx
from pydantic import BaseModel, ConfigDict, Field

from agent.tools.base import Tool

# Берем путь из переменной окружения или используем ./workspace по умолчанию
DEFAULT_WORKSPACE = Path(os.getenv("AGENT_WORKSPACE", "workspace")).resolve()


def _resolve_safe_docx_path(
    relative_path: str,
    workspace_dir: Path = DEFAULT_WORKSPACE,
) -> Path:
    """Проверяет безопасность пути и гарантирует, что он ведет к .docx внутри workspace."""
    workspace_dir.mkdir(parents=True, exist_ok=True)

    # Убираем ведущие слэши, чтобы "/test.docx" воспринимался как "workspace/test.docx", а не корень диска
    clean_rel = relative_path.lstrip("/\\")
    target = (workspace_dir / clean_rel).resolve()

    if workspace_dir not in target.parents:
        raise ValueError(f"Access denied: '{relative_path}' is outside the workspace.")

    if target.suffix.lower() != ".docx":
        raise ValueError("File must have a .docx extension.")

    return target


# --- Схемы входных данных ---

class ReadDocxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(..., description="Relative path to the .docx file inside workspace (e.g. 'report.docx').")


class CreateDocxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(..., description="Relative path for the new .docx file (e.g. 'notes/summary.docx').")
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
    """Читает непустые абзацы и таблицы из .docx файла."""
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

    return {
        "path": str(target.relative_to(DEFAULT_WORKSPACE)),
        "paragraphs": paragraphs,
        "tables": tables,
        "paragraph_count": len(paragraphs),
        "table_count": len(tables),
    }


def create_docx(
    path: str,
    title: Optional[str] = None,
    paragraphs: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Создает новый .docx документ с заголовком и списком абзацев."""
    target = _resolve_safe_docx_path(path)
    # Создаем промежуточные подпапки, если агент указал путь вроде "folder/doc.docx"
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

    return {
        "status": "created",
        "path": str(target.relative_to(DEFAULT_WORKSPACE)),
        "paragraphs_written": written,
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

    return {
        "status": "appended",
        "path": str(target.relative_to(DEFAULT_WORKSPACE)),
        "paragraphs_appended": appended,
    }


# --- Регистрация объектов Tool ---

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
