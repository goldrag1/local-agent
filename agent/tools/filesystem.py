"""File system tools — sandboxed to FILE_SANDBOX directory."""

import pathlib

from .base import Tool, validate_string
from .. import config
from ..diff import show_diff


def _safe_path(filepath: str) -> pathlib.Path:
    """Resolve path and reject anything escaping the sandbox."""
    sandbox = pathlib.Path(config.FILE_SANDBOX).resolve()
    sandbox.mkdir(parents=True, exist_ok=True)
    target = (sandbox / filepath).resolve()
    if not str(target).startswith(str(sandbox)):
        raise ValueError(f"Access denied: '{filepath}' is outside the sandbox.")
    return target


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read a file's content from the agent workspace."
    parameters = {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Relative path, e.g. notes/todo.txt",
            }
        },
        "required": ["filepath"],
    }

    def execute(self, filepath: str) -> str:
        validate_string(filepath, "filepath", max_len=500)
        try:
            target = _safe_path(filepath)
        except ValueError as e:
            return str(e)
        if not target.is_file():
            return f"File not found: {filepath}"
        if target.stat().st_size > config.MAX_FILE_SIZE:
            return f"File too large (limit {config.MAX_FILE_SIZE} bytes)."
        return target.read_text(encoding="utf-8", errors="replace")


class WriteFileTool(Tool):
    name = "write_file"
    description = "Write content to a file in the workspace. Creates dirs as needed."
    parameters = {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Relative path, e.g. notes/todo.txt",
            },
            "content": {
                "type": "string",
                "description": "Text content to write",
            },
        },
        "required": ["filepath", "content"],
    }

    def execute(self, filepath: str, content: str) -> str:
        validate_string(filepath, "filepath", max_len=500)
        if not isinstance(content, str):
            return "Content must be a string."
        if len(content.encode()) > config.MAX_FILE_SIZE:
            return f"Content too large (limit {config.MAX_FILE_SIZE} bytes)."
        try:
            target = _safe_path(filepath)
        except ValueError as e:
            return str(e)
        old_content = ""
        if target.is_file():
            old_content = target.read_text(encoding="utf-8", errors="replace")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        show_diff(filepath, old_content, content)
        action = "Updated" if old_content else "Created"
        return f"{action} {filepath} ({len(content)} chars)."


class AppendFileTool(Tool):
    name = "append_file"
    description = "Append text to a file, or create it if it doesn't exist."
    parameters = {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Relative path in the workspace",
            },
            "content": {
                "type": "string",
                "description": "Text to append",
            },
        },
        "required": ["filepath", "content"],
    }

    def execute(self, filepath: str, content: str) -> str:
        validate_string(filepath, "filepath", max_len=500)
        if not isinstance(content, str):
            return "Content must be a string."
        try:
            target = _safe_path(filepath)
        except ValueError as e:
            return str(e)
        if target.is_file() and target.stat().st_size + len(content.encode()) > config.MAX_FILE_SIZE:
            return f"Would exceed size limit ({config.MAX_FILE_SIZE} bytes)."
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as f:
            f.write(content)
        return f"Appended {len(content)} chars to {filepath}."


class ListDirectoryTool(Tool):
    name = "list_directory"
    description = "List files and subdirectories in the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "dirpath": {
                "type": "string",
                "description": "Relative dir path, or '.' for root",
            }
        },
        "required": [],
    }

    def execute(self, dirpath: str = ".") -> str:
        validate_string(dirpath, "dirpath", max_len=500)
        try:
            target = _safe_path(dirpath)
        except ValueError as e:
            return str(e)
        if not target.is_dir():
            return f"Directory not found: {dirpath}"
        entries = sorted(target.iterdir())
        if not entries:
            return f"Directory '{dirpath}' is empty."
        sandbox = pathlib.Path(config.FILE_SANDBOX).resolve()
        lines = []
        for e in entries[:100]:
            rel = e.relative_to(sandbox)
            suffix = "/" if e.is_dir() else f"  ({e.stat().st_size} bytes)"
            lines.append(f"  {rel}{suffix}")
        return f"Contents of '{dirpath}' ({len(entries)} items):\n" + "\n".join(lines)


class DeleteFileTool(Tool):
    name = "delete_file"
    description = "Delete a file from the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Relative path of the file to delete",
            }
        },
        "required": ["filepath"],
    }

    def execute(self, filepath: str) -> str:
        validate_string(filepath, "filepath", max_len=500)
        try:
            target = _safe_path(filepath)
        except ValueError as e:
            return str(e)
        if not target.is_file():
            return f"File not found: {filepath}"
        target.unlink()
        return f"Deleted {filepath}."


class CreateDirectoryTool(Tool):
    name = "create_directory"
    description = "Create a directory (and parents) in the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "dirpath": {
                "type": "string",
                "description": "Relative path, e.g. projects/my-app",
            }
        },
        "required": ["dirpath"],
    }

    def execute(self, dirpath: str) -> str:
        validate_string(dirpath, "dirpath", max_len=500)
        try:
            target = _safe_path(dirpath)
        except ValueError as e:
            return str(e)
        if target.is_dir():
            return f"Directory already exists: {dirpath}"
        target.mkdir(parents=True, exist_ok=True)
        return f"Created directory: {dirpath}"


class DeleteDirectoryTool(Tool):
    name = "delete_directory"
    description = "Delete an empty directory from the workspace. Refuses if not empty."
    parameters = {
        "type": "object",
        "properties": {
            "dirpath": {
                "type": "string",
                "description": "Relative path of the directory to delete",
            }
        },
        "required": ["dirpath"],
    }

    def execute(self, dirpath: str) -> str:
        validate_string(dirpath, "dirpath", max_len=500)
        try:
            target = _safe_path(dirpath)
        except ValueError as e:
            return str(e)
        if not target.is_dir():
            return f"Directory not found: {dirpath}"
        children = list(target.iterdir())
        if children:
            return f"Directory not empty ({len(children)} items). Delete contents first."
        target.rmdir()
        return f"Deleted directory: {dirpath}"


class MoveFileTool(Tool):
    name = "move_file"
    description = "Move or rename a file within the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Current relative path",
            },
            "destination": {
                "type": "string",
                "description": "New relative path",
            },
        },
        "required": ["source", "destination"],
    }

    def execute(self, source: str, destination: str) -> str:
        validate_string(source, "source", max_len=500)
        validate_string(destination, "destination", max_len=500)
        try:
            src = _safe_path(source)
            dst = _safe_path(destination)
        except ValueError as e:
            return str(e)
        if not src.exists():
            return f"Source not found: {source}"
        if dst.exists():
            return f"Destination already exists: {destination}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        return f"Moved {source} -> {destination}"
