from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List
from pydantic import BaseModel, ConfigDict, Field

from agent.tools.base import Tool
from agent.tools import sandbox
from agent.tools.sandbox import (
    DENY_BASENAMES,
    DENY_PATH_PARTS,
    DENY_SUFFIXES,
    SandboxViolation,
    resolve_workspace_path,
)

MAX_FILE_SIZE_BYTES = 200 * 1024  


class ListFilesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subdir: str = Field(
        default=".",
        description="Relative subdirectory inside workspace to list. Defaults to workspace root.",
    )


class ReadFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(..., description="Relative path to the text/code file inside workspace.")


class WriteFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(..., description="Relative path to create or overwrite a file.")
    content: str = Field(..., description="Full text content to write into the file.")


class EditFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(..., description="Relative path to an existing file.")
    old_text: str = Field(..., description="Exact substring to find and replace.")
    new_text: str = Field(..., description="Replacement text.")


# --- Реализация функций ---

def list_files(subdir: str = ".") -> Dict[str, Any]:
    """Возвращает список файлов и директорий внутри workspace (с фильтрацией по deny-листам sandbox.py)."""
    target_dir = resolve_workspace_path(subdir)
    if not target_dir.exists() or not target_dir.is_dir():
        raise FileNotFoundError(f"Directory '{subdir}' does not exist.")

    files: List[str] = []
    dirs: List[str] = []

    for root, dirnames, filenames in os.walk(target_dir, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in DENY_PATH_PARTS]
        rel_root = Path(root).relative_to(sandbox.WORKSPACE_ROOT)

        for d in sorted(dirnames):
            dirs.append(str(rel_root / d))

        for f in sorted(filenames):
            if f in DENY_BASENAMES or Path(f).suffix.lower() in DENY_SUFFIXES:
                continue
            files.append(str(rel_root / f))

    rel_dir = str(target_dir.relative_to(sandbox.WORKSPACE_ROOT))
    return {
        "directory": rel_dir,
        "directories": dirs,
        "files": files,
        "audit": {"directory": rel_dir, "file_count": len(files), "dir_count": len(dirs)},
    }


def read_file(path: str) -> Dict[str, Any]:
    """Читает текстовый файл из workspace и возвращает содержимое с номерами строк."""
    target = resolve_workspace_path(path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File '{path}' does not exist.")

    size_bytes = target.stat().st_size
    if size_bytes > MAX_FILE_SIZE_BYTES:
        raise SandboxViolation(f"File '{path}' is too large (> {MAX_FILE_SIZE_BYTES} bytes).")

    raw_text = target.read_text(encoding="utf-8")
    lines = raw_text.splitlines()
    numbered = "\n".join(f"{idx}: {line}" for idx, line in enumerate(lines, start=1))
    rel_path = str(target.relative_to(sandbox.WORKSPACE_ROOT))

    return {
        "path": rel_path,
        "line_count": len(lines),
        "content": numbered,
        "audit": {"path": rel_path, "bytes_read": size_bytes, "line_count": len(lines)},
    }


def write_file(path: str, content: str) -> Dict[str, Any]:
    """Создаёт новый файл или полностью перезаписывает существующий внутри workspace."""
    target = resolve_workspace_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    rel_path = str(target.relative_to(sandbox.WORKSPACE_ROOT))
    bytes_written = len(content.encode("utf-8"))

    return {
        "status": "written",
        "path": rel_path,
        "bytes_written": bytes_written,
        "audit": {"path": rel_path, "bytes_written": bytes_written},
    }


def edit_file(path: str, old_text: str, new_text: str) -> Dict[str, Any]:
    """Точечно заменяет уникальный фрагмент текста в файле."""
    target = resolve_workspace_path(path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File '{path}' does not exist.")

    content = target.read_text(encoding="utf-8")
    occurrences = content.count(old_text)

    if occurrences == 0:
        raise ValueError("old_text was not found in the file. Read the file first to check exact indentation.")
    if occurrences > 1:
        raise ValueError(f"old_text found {occurrences} times. Provide more surrounding context to make it unique.")

    updated_content = content.replace(old_text, new_text, 1)
    target.write_text(updated_content, encoding="utf-8")
    rel_path = str(target.relative_to(sandbox.WORKSPACE_ROOT))

    return {
        "status": "edited",
        "path": rel_path,
        "audit": {"path": rel_path},
    }


# --- Регистрация объектов Tool ---

list_files_tool = Tool(
    name="list_files",
    description="List all files and directories inside the project workspace.",
    input_schema=ListFilesInput,
    func=list_files,
)

read_file_tool = Tool(
    name="read_file",
    description="Read a code or text file from the workspace with line numbers.",
    input_schema=ReadFileInput,
    func=read_file,
)

write_file_tool = Tool(
    name="write_file",
    description="Create a new file or overwrite an existing file in the workspace.",
    input_schema=WriteFileInput,
    func=write_file,
)

edit_file_tool = Tool(
    name="edit_file",
    description="Replace an exact unique block of text in an existing file. Always read_file first.",
    input_schema=EditFileInput,
    func=edit_file,
)
