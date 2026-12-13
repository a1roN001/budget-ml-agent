from pathlib import Path
import pytest

from agent.tools import create_default_registry, sandbox
from agent.tools.coding_tools import MAX_FILE_SIZE_BYTES


@pytest.fixture
def isolated_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Подменяет WORKSPACE_ROOT на временную папку pytest, чтобы не трогать реальный workspace."""
    ws = tmp_path / "workspace"
    ws.mkdir()
    monkeypatch.setattr(sandbox, "WORKSPACE_ROOT", ws.resolve())
    return ws


def test_registry_has_coding_tools() -> None:
    registry = create_default_registry()
    assert registry.get("list_files") is not None
    assert registry.get("read_file") is not None
    assert registry.get("write_file") is not None
    assert registry.get("edit_file") is not None
    assert registry.get("run_command") is None


def test_write_list_read_edit_cycle(isolated_workspace: Path) -> None:
    registry = create_default_registry()

    # 1. Запись файла во вложенную папку
    write_res = registry.execute(
        "write_file",
        {"path": "src/hello.py", "content": "def greet():\n    return 'hi'\n"},
    )
    assert write_res.success is True
    assert write_res.data["path"] == str(Path("src/hello.py"))

    # 2. Просмотр списка файлов
    list_res = registry.execute("list_files", {"subdir": "."})
    assert list_res.success is True
    assert str(Path("src/hello.py")) in list_res.data["files"]

    # 3. Чтение с номерами строк
    read_res = registry.execute("read_file", {"path": "src/hello.py"})
    assert read_res.success is True
    assert "1: def greet():" in read_res.data["content"]

    # 4. Точечное редактирование
    edit_res = registry.execute(
        "edit_file",
        {
            "path": "src/hello.py",
            "old_text": "return 'hi'",
            "new_text": "return 'hello world'",
        },
    )
    assert edit_res.success is True

    read_after = registry.execute("read_file", {"path": "src/hello.py"})
    assert "2:     return 'hello world'" in read_after.data["content"]


def test_edit_file_fails_on_non_unique_match(isolated_workspace: Path) -> None:
    registry = create_default_registry()
    registry.execute("write_file", {"path": "dup.txt", "content": "item\nitem\n"})

    edit_res = registry.execute(
        "edit_file",
        {"path": "dup.txt", "old_text": "item", "new_text": "changed"},
    )
    assert edit_res.success is False
    assert "2 times" in (edit_res.error or "")


@pytest.mark.parametrize(
    "malicious_path",
    [
        "../outside.txt",
        "../../agent/config.py",
        ".env",
        "subdir/.env.local",
        "private.key",
        "logs/usage.jsonl",
        ".git/config",
    ],
)
def test_sandbox_blocks_forbidden_paths(
    isolated_workspace: Path, malicious_path: str
) -> None:
    registry = create_default_registry()

    write_res = registry.execute(
        "write_file", {"path": malicious_path, "content": "hack"}
    )
    assert write_res.success is False
    assert "Access denied" in (write_res.error or "")

    read_res = registry.execute("read_file", {"path": malicious_path})
    assert read_res.success is False
    assert "Access denied" in (read_res.error or "")


def test_read_file_rejects_oversized_file(isolated_workspace: Path) -> None:
    registry = create_default_registry()
    big_file = isolated_workspace / "big.txt"
    big_file.write_bytes(b"a" * (MAX_FILE_SIZE_BYTES + 1))

    res = registry.execute("read_file", {"path": "big.txt"})
    assert res.success is False
    assert "too large" in (res.error or "")
