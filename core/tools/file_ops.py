"""Sandboxed file operations for Jarvis workspace."""

import logging
from pathlib import Path

log = logging.getLogger(__name__)


def _safe_path(workspace: str, relative_path: str) -> Path | None:
    """Resolve path and ensure it stays within workspace."""
    workspace_dir = Path(workspace).resolve()
    workspace_dir.mkdir(parents=True, exist_ok=True)
    target = (workspace_dir / relative_path).resolve()
    if not str(target).startswith(str(workspace_dir)):
        return None
    return target


def read_file(workspace: str, path: str) -> dict:
    """Read a file from the workspace directory."""
    target = _safe_path(workspace, path)
    if target is None:
        return {"error": "Access denied: path is outside workspace"}
    if not target.exists():
        return {"error": f"File not found: {path}"}
    if not target.is_file():
        return {"error": f"Not a file: {path}"}
    try:
        content = target.read_text(encoding="utf-8")
        return {"path": path, "content": content, "size": len(content)}
    except Exception as e:
        return {"error": f"Failed to read file: {str(e)}"}


def write_file(workspace: str, path: str, content: str) -> dict:
    """Write content to a file in the workspace directory."""
    target = _safe_path(workspace, path)
    if target is None:
        return {"error": "Access denied: path is outside workspace"}
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"path": path, "size": len(content), "status": "written"}
    except Exception as e:
        return {"error": f"Failed to write file: {str(e)}"}


def list_files(workspace: str, path: str = ".") -> dict:
    """List files in the workspace directory."""
    target = _safe_path(workspace, path)
    if target is None:
        return {"error": "Access denied: path is outside workspace"}
    if not target.exists():
        return {"error": f"Directory not found: {path}"}
    if not target.is_dir():
        return {"error": f"Not a directory: {path}"}
    try:
        entries = []
        for item in sorted(target.iterdir()):
            entries.append({
                "name": item.name,
                "type": "dir" if item.is_dir() else "file",
                "size": item.stat().st_size if item.is_file() else None,
            })
        return {"path": path, "entries": entries}
    except Exception as e:
        return {"error": f"Failed to list files: {str(e)}"}
