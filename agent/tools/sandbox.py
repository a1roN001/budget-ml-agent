"""Shared filesystem security boundary for ALL sandbox-backed tools.

This module is the SINGLE path-resolution and deny-list layer. Coding tools,
docx tools, and any future filesystem-backed tool MUST route through
resolve_workspace_path(). Do NOT duplicate this logic per track: a forked
guard is a forgotten guard.

Non-goals enforced here and downstream:
- no code execution, no subprocess, no shell;
- no macro execution;
- no IDE/editor control;
- no network access from tools.
"""

from __future__ import annotations

import os
from pathlib import Path

# Project root: agent/tools/sandbox.py -> parents[2] == repo root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Agent's own source tree. Tools must never read or write into it, even if
# WORKSPACE_ROOT is misconfigured to the repo root (self-modification guard).
AGENT_SOURCE_DIR = (PROJECT_ROOT / "agent").resolve()

_raw_workspace = os.getenv("AGENT_WORKSPACE", "workspace")
_ws = Path(_raw_workspace)
WORKSPACE_ROOT = (_ws if _ws.is_absolute() else (PROJECT_ROOT / _ws)).resolve()

# Deny-lists. Matched against the RELATIVE path inside workspace, so they hold
# regardless of how the caller spelled the input.
DENY_BASENAMES = {
    ".env",
    ".env.local",
    "secrets.env",
    "credentials",
    "service-account.json",
}
DENY_SUFFIXES = {
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".secret",
}
DENY_PATH_PARTS = {
    "logs",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
}


class SandboxViolation(ValueError):
    """Raised when a requested path escapes the workspace or hits a deny rule.

    Subclasses ValueError so the tool registry can convert it into a
    controlled ToolResult error instead of crashing the agent.
    """


def _is_within(parent: Path, candidate: Path) -> bool:
    return candidate == parent or parent in candidate.parents


def resolve_workspace_path(user_path: str = ".") -> Path:
    """Resolve a caller-supplied path to an absolute path inside WORKSPACE_ROOT.

    Raises SandboxViolation on traversal, symlink escape, absolute paths that
    leave the workspace, deny-listed components, or agent-source access.
    Error messages reference only the caller-supplied relative string, never
    absolute host paths, to avoid leaking filesystem layout into logs.
    """
    cleaned = (user_path or ".").lstrip("/\\")
    target = (WORKSPACE_ROOT / cleaned).resolve()

    # Containment: catches ../ traversal AND symlink escape (resolve() follows
    # symlinks, so a link pointing outside fails this check).
    if not _is_within(WORKSPACE_ROOT, target):
        raise SandboxViolation(
            f"Access denied: '{user_path}' resolves outside the workspace."
        )

    rel = target.relative_to(WORKSPACE_ROOT)
    parts = set(rel.parts)

    if parts & DENY_PATH_PARTS:
        raise SandboxViolation(
            f"Access denied: '{user_path}' contains a protected directory."
        )
    if rel.name in DENY_BASENAMES:
        raise SandboxViolation(
            f"Access denied: '{user_path}' is a protected file."
        )
    if rel.suffix.lower() in DENY_SUFFIXES:
        raise SandboxViolation(
            f"Access denied: '{user_path}' has a protected extension."
        )

    # Self-modification guard: even if WORKSPACE_ROOT == PROJECT_ROOT, the
    # agent must not touch its own source.
    if _is_within(AGENT_SOURCE_DIR, target):
        raise SandboxViolation(
            f"Access denied: '{user_path}' points into the agent source tree."
        )

    return target