"""OpenCode-style sandboxed file tools for Research Desk."""

from __future__ import annotations

import glob as glob_module
import os
from typing import Any

MAX_READ_CHARS = 12_000
WORKSPACE_ROOT = os.path.abspath(os.environ.get("WORKSPACE_ROOT", "."))

# Do not expose local secrets or internal session JSON through model file tools.
PROTECTED_PARTS = {".git", "__pycache__"}
PROTECTED_FILES = {".env"}
PROTECTED_PREFIXES = [os.path.join(".agent", "sessions")]


def set_workspace(root: str) -> None:
    """Update workspace root from Agent.__init__."""
    global WORKSPACE_ROOT
    WORKSPACE_ROOT = os.path.abspath(root)


def _relative(path: str) -> str:
    return os.path.relpath(path, WORKSPACE_ROOT)


def _is_protected(full_path: str) -> bool:
    rel = _relative(full_path)
    rel_parts = set(rel.split(os.sep))

    if os.path.basename(rel) in PROTECTED_FILES:
        return True

    if rel_parts & PROTECTED_PARTS:
        return True

    for prefix in PROTECTED_PREFIXES:
        if rel == prefix or rel.startswith(prefix + os.sep):
            return True

    return False


def resolve_path(path: str) -> str:
    """
    Resolve a path inside WORKSPACE_ROOT only.

    This prevents paths such as ../../secret.txt or /etc/passwd from escaping
    the project sandbox.
    """
    if path is None or str(path).strip() == "":
        path = "."

    full_path = os.path.abspath(os.path.join(WORKSPACE_ROOT, path))

    if os.path.commonpath([WORKSPACE_ROOT, full_path]) != WORKSPACE_ROOT:
        raise ValueError("Path escapes workspace")

    return full_path


def read_file(path: str, start_line: int = 1, read_lines: int = 200) -> dict[str, Any]:
    """Read a file with line numbers, pagination, metadata, and truncation."""
    try:
        full_path = resolve_path(path)

        if _is_protected(full_path):
            return {"error": f"Protected path cannot be read: {path}"}

        if not os.path.exists(full_path):
            return {"error": f"File not found: {path}"}

        if os.path.isdir(full_path):
            return {"error": f"Path is a directory, not a file: {path}"}

        start_line = int(start_line)
        read_lines = int(read_lines)

        if start_line < 1:
            return {"error": "start_line must be >= 1"}

        if read_lines < 1:
            return {"error": "read_lines must be >= 1"}

        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()

        total_lines = len(lines)
        start_index = start_line - 1

        if start_index >= total_lines:
            return {
                "content": "",
                "path": path,
                "start_line": start_line,
                "end_line": start_line,
                "total_lines": total_lines,
                "has_more": False,
                "truncated": False,
            }

        requested_end = min(start_index + read_lines, total_lines)
        output_lines: list[str] = []
        current_chars = 0
        truncated = False

        for i in range(start_index, requested_end):
            numbered_line = f"{i + 1:4}| {lines[i]}"
            next_len = len(numbered_line) + 1

            if current_chars + next_len > MAX_READ_CHARS:
                truncated = True
                break

            output_lines.append(numbered_line)
            current_chars += next_len

        end_line = start_line + len(output_lines) - 1 if output_lines else start_line

        return {
            "content": "\n".join(output_lines),
            "path": path,
            "start_line": start_line,
            "end_line": end_line,
            "total_lines": total_lines,
            "has_more": end_line < total_lines,
            "truncated": truncated,
        }

    except Exception as e:
        return {"error": str(e)}


def write_file(path: str, content: str) -> dict[str, Any]:
    """Create or overwrite a file inside the workspace."""
    try:
        full_path = resolve_path(path)

        if _is_protected(full_path):
            return {"error": f"Protected path cannot be written: {path}"}

        os.makedirs(os.path.dirname(full_path), exist_ok=True)

        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)

        return {
            "content": f"Wrote {len(content)} characters to {path}",
            "path": path,
        }

    except Exception as e:
        return {"error": str(e)}


def _diff_preview(old_lines: list[str], new_lines: list[str], limit: int = 20) -> str:
    preview: list[str] = []

    for line in old_lines[:limit]:
        preview.append(f"- {line}")

    for line in new_lines[:limit]:
        preview.append(f"+ {line}")

    if len(old_lines) > limit or len(new_lines) > limit:
        preview.append("... diff truncated ...")

    return "\n".join(preview) if preview else "(no text preview)"


def edit_file(
    path: str,
    operation: str,
    start_line: int,
    end_line: int | None = None,
    content: str | None = None,
) -> dict[str, Any]:
    """Line-level edit tool: replace, delete, or append."""
    try:
        full_path = resolve_path(path)

        if _is_protected(full_path):
            return {"error": f"Protected path cannot be edited: {path}"}

        if not os.path.exists(full_path):
            return {"error": f"File not found: {path}"}

        if os.path.isdir(full_path):
            return {"error": f"Path is a directory, not a file: {path}"}

        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()

        operation = operation.lower().strip()
        start_line = int(start_line)

        if operation not in {"replace", "delete", "append"}:
            return {"error": "operation must be one of: replace, delete, append"}

        old_lines: list[str] = []
        new_lines: list[str] = []

        if operation == "append":
            if content is None:
                return {"error": "append operation requires content"}

            if start_line < 0 or start_line > len(lines):
                return {"error": f"start_line must be between 0 and {len(lines)} for append"}

            new_lines = content.splitlines()
            insert_index = start_line
            lines[insert_index:insert_index] = new_lines

        else:
            if start_line < 1:
                return {"error": "start_line must be >= 1"}

            if end_line is None:
                end_line = start_line

            end_line = int(end_line)

            if end_line < start_line:
                return {"error": "end_line must be >= start_line"}

            if end_line > len(lines):
                return {"error": f"end_line is too large. File has {len(lines)} lines"}

            start_index = start_line - 1
            end_index = end_line
            old_lines = lines[start_index:end_index]

            if operation == "delete":
                new_lines = []
            else:
                if content is None:
                    return {"error": "replace operation requires content"}
                new_lines = content.splitlines()

            lines[start_index:end_index] = new_lines

        final_text = "\n".join(lines)
        if final_text:
            final_text += "\n"

        with open(full_path, "w", encoding="utf-8") as f:
            f.write(final_text)

        return {
            "content": (
                f"Edited {path}\n"
                f"Operation: {operation}\n"
                f"Diff preview:\n{_diff_preview(old_lines, new_lines)}"
            ),
            "path": path,
            "operation": operation,
        }

    except Exception as e:
        return {"error": str(e)}


def list_files(path: str = ".", pattern: str = "*") -> dict[str, Any]:
    """List files inside the workspace using a glob pattern."""
    try:
        full_path = resolve_path(path)

        if not os.path.exists(full_path):
            return {"error": f"Path not found: {path}"}

        if not os.path.isdir(full_path):
            return {"error": f"Path is not a directory: {path}"}

        search_pattern = os.path.join(full_path, pattern)
        matches = glob_module.glob(search_pattern, recursive=True)

        items: list[str] = []

        for match in sorted(matches):
            abs_match = os.path.abspath(match)

            if os.path.commonpath([WORKSPACE_ROOT, abs_match]) != WORKSPACE_ROOT:
                continue

            if _is_protected(abs_match):
                continue

            rel_path = os.path.relpath(abs_match, WORKSPACE_ROOT)
            if os.path.isdir(abs_match):
                rel_path += "/"

            items.append(rel_path)

        max_items = 200
        shown = items[:max_items]

        return {
            "content": "\n".join(shown) if shown else "(no files found)",
            "count": len(items),
            "truncated": len(items) > max_items,
        }

    except Exception as e:
        return {"error": str(e)}
