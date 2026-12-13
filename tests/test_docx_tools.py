from __future__ import annotations
import os, zipfile
from pathlib import Path
import pytest
import docx

from agent.tools import docx_tools as dt
from agent.tools.sandbox import SandboxViolation, resolve_workspace_path


@pytest.fixture
def ws(tmp_path, monkeypatch):
    w = tmp_path / "workspace"; w.mkdir()
    monkeypatch.setattr("agent.tools.sandbox.WORKSPACE_ROOT", w.resolve())
    # keep agent source OUT of the temp workspace
    monkeypatch.setattr("agent.tools.sandbox.AGENT_SOURCE_DIR", (tmp_path / "agent_src").resolve())
    return w


def _mk(ws: Path, name: str, paras=("a", "b")) -> Path:
    d = docx.Document()
    for p in paras: d.add_paragraph(p)
    t = ws / name; t.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(t)); return t


def test_read_traversal_blocked(ws):
    (ws.parent / "out.docx").save if False else None
    _mk(ws.parent, "outside.docx")  # outside ws root
    with pytest.raises(SandboxViolation):
        dt.read_docx("../outside.docx")


def test_wrong_extension_blocked(ws):
    (ws / "note.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        dt.read_docx("note.txt")


def test_create_then_read_roundtrip(ws):
    dt.create_docx("r.docx", title="T", paragraphs=["one", "two"])
    res = dt.read_docx("r.docx")
    assert res["truncated"] is False
    assert any(b["text"] == "one" for b in res["content"])


def test_create_refuses_overwrite(ws):
    _mk(ws, "x.docx")
    with pytest.raises(ValueError):
        dt.create_docx("x.docx", paragraphs=["y"])


def test_append_atomic_failure_keeps_original(ws, monkeypatch):
    p = _mk(ws, "a.docx", paras=("orig",))
    def boom(*_a, **_k): raise OSError("disk full")
    monkeypatch.setattr(dt.os, "replace", boom)
    with pytest.raises(OSError):
        dt.append_to_docx("a.docx", paragraphs=("new",))
    assert docx.Document(str(p)).paragraphs[0].text == "orig"
    assert not (ws / "a.docx.tmp").exists()


def test_edit_table_update_and_append(ws):
    p = _mk(ws, "t.docx")
    d = docx.Document(str(p)); d.add_table(rows=1, cols=2); d.save(str(p))
    from agent.tools.docx_tools import CellUpdate
    res = dt.edit_docx_table("t.docx", table_index=0,
                             update_cells=[CellUpdate(row=0, col=0, value="H")],
                             append_rows=[["r1c1", "r1c2"]])
    assert res["cells_updated"] == 1 and res["rows_appended"] == 1


def test_edit_table_drops_extra_cells_reported(ws):
    p = _mk(ws, "t.docx")
    d = docx.Document(str(p)); d.add_table(rows=1, cols=1); d.save(str(p))
    res = dt.edit_docx_table("t.docx", append_rows=[["a", "b", "c"]])
    assert res["cells_dropped"] == 2  # M2: not silent


def test_zip_bomb_gate(monkeypatch, ws):
    p = _mk(ws, "z.docx")
    monkeypatch.setattr(dt, "MAX_DOCX_DECOMPRESSED_BYTES", 10)  # tiny
    with pytest.raises(ValueError):
        dt.read_docx("z.docx")


def test_read_truncation(monkeypatch, ws):
    _mk(ws, "big.docx", paras=tuple(f"p{i}" for i in range(1000)))
    monkeypatch.setattr(dt, "MAX_DOCX_BLOCKS", 5)
    res = dt.read_docx("big.docx")
    assert res["truncated"] is True and len(res["content"]) <= 5


def test_audit_has_no_document_text(ws):
    dt.create_docx("s.docx", paragraphs=["SECRET-TEXT-XYZ"])
    res = dt.read_docx("s.docx")
    blob = " ".join(str(v) for v in res["audit"].values())
    assert "SECRET-TEXT-XYZ" not in blob  # audit carries metadata only