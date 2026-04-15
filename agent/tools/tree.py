"""Tree tool — recursive directory view with depth control."""

import os

from .base import Tool, validate_string
from .filesystem import _safe_path
from .. import config


class TreeTool(Tool):
    name = "tree"
    description = "Show a recursive directory tree of the workspace with file sizes."
    parameters = {
        "type": "object",
        "properties": {
            "dirpath": {
                "type": "string",
                "description": "Relative directory path (default: workspace root)",
            },
            "max_depth": {
                "type": "number",
                "description": "Max depth to recurse (default 3)",
            },
        },
        "required": [],
    }

    def execute(self, dirpath: str = ".", max_depth: float = 3) -> str:
        validate_string(dirpath, "dirpath", max_len=500)
        max_depth = min(int(max_depth), 8)

        try:
            root = _safe_path(dirpath)
        except ValueError as e:
            return str(e)

        if not root.is_dir():
            return f"Directory not found: {dirpath}"

        lines = [f"{dirpath}/"]
        file_count = 0
        dir_count = 0
        total_size = 0

        file_count, dir_count, total_size = self._walk(
            root, lines, "", 0, max_depth, config.FILE_SANDBOX
        )

        summary = f"\n{dir_count} directories, {file_count} files"
        if total_size > 0:
            summary += f", {self._human_size(total_size)} total"
        lines.append(summary)
        return "\n".join(lines)

    def _walk(self, path, lines, prefix, depth, max_depth, sandbox):
        if depth >= max_depth:
            return 0, 0, 0

        entries = sorted(path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
        entries = [e for e in entries if not e.name.startswith(".")]

        file_count = 0
        dir_count = 0
        total_size = 0

        for i, entry in enumerate(entries):
            if len(lines) > 200:
                lines.append(f"{prefix}... (truncated)")
                break

            is_last = i == len(entries) - 1
            connector = "└── " if is_last else "├── "
            extension = "    " if is_last else "│   "

            if entry.is_dir():
                dir_count += 1
                lines.append(f"{prefix}{connector}{entry.name}/")
                fc, dc, ts = self._walk(
                    entry, lines, prefix + extension, depth + 1, max_depth, sandbox
                )
                file_count += fc
                dir_count += dc
                total_size += ts
            else:
                size = entry.stat().st_size
                file_count += 1
                total_size += size
                lines.append(f"{prefix}{connector}{entry.name}  ({self._human_size(size)})")

        return file_count, dir_count, total_size

    @staticmethod
    def _human_size(size):
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024:
                return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
            size /= 1024
        return f"{size:.1f}TB"
