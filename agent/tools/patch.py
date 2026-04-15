"""Patch file tool — edit specific lines without rewriting the entire file."""

from .base import Tool, validate_string
from .filesystem import _safe_path
from .. import config
from ..diff import show_diff


class PatchFileTool(Tool):
    name = "patch_file"
    description = "Replace a specific string in a file. More precise than write_file for edits."
    parameters = {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Relative path to the file",
            },
            "old_text": {
                "type": "string",
                "description": "Exact text to find and replace (must be unique in the file)",
            },
            "new_text": {
                "type": "string",
                "description": "Replacement text",
            },
        },
        "required": ["filepath", "old_text", "new_text"],
    }

    def execute(self, filepath: str, old_text: str, new_text: str) -> str:
        validate_string(filepath, "filepath", max_len=500)
        if not isinstance(old_text, str) or not old_text:
            return "old_text cannot be empty."
        if not isinstance(new_text, str):
            return "new_text must be a string."
        if old_text == new_text:
            return "old_text and new_text are identical — nothing to change."

        try:
            target = _safe_path(filepath)
        except ValueError as e:
            return str(e)

        if not target.is_file():
            return f"File not found: {filepath}"

        content = target.read_text(encoding="utf-8", errors="replace")
        count = content.count(old_text)

        if count == 0:
            return f"old_text not found in {filepath}."
        if count > 1:
            return f"old_text appears {count} times — must be unique. Add more context to disambiguate."

        new_content = content.replace(old_text, new_text, 1)
        target.write_text(new_content, encoding="utf-8")
        show_diff(filepath, content, new_content)
        return f"Patched {filepath}: replaced 1 occurrence ({len(old_text)} -> {len(new_text)} chars)."
