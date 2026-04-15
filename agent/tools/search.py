"""Search tool — grep/regex across files in the workspace."""

import os
import re

from .base import Tool, validate_string
from .. import config
from .filesystem import _safe_path


class SearchFilesTool(Tool):
    name = "search_files"
    description = "Search for a regex pattern across files in the workspace. Returns matching lines with file paths and line numbers."
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "Regex pattern to search for, e.g. 'def main' or 'TODO'",
            },
            "glob": {
                "type": "string",
                "description": "File glob filter, e.g. '*.py' or '*.js' (default: all files)",
            },
            "dirpath": {
                "type": "string",
                "description": "Subdirectory to search in (default: entire workspace)",
            },
        },
        "required": ["pattern"],
    }

    def execute(self, pattern: str, glob: str = "*", dirpath: str = ".") -> str:
        validate_string(pattern, "pattern", max_len=500)

        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error as e:
            return f"Invalid regex: {e}"

        try:
            search_root = _safe_path(dirpath)
        except ValueError as e:
            return str(e)

        if not search_root.is_dir():
            return f"Directory not found: {dirpath}"

        import fnmatch

        matches = []
        files_searched = 0
        max_matches = 50
        max_files = 500

        for root, dirs, files in os.walk(str(search_root)):
            # Skip hidden dirs and common non-code dirs
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in (
                "node_modules", "__pycache__", ".git", "venv", ".venv", "dist", "build"
            )]

            for fname in files:
                if files_searched >= max_files:
                    break
                if not fnmatch.fnmatch(fname, glob):
                    continue

                fpath = os.path.join(root, fname)
                files_searched += 1

                try:
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        for line_num, line in enumerate(f, 1):
                            if regex.search(line):
                                rel = os.path.relpath(fpath, config.FILE_SANDBOX)
                                matches.append(f"  {rel}:{line_num}: {line.rstrip()}")
                                if len(matches) >= max_matches:
                                    break
                except (OSError, UnicodeDecodeError):
                    continue

                if len(matches) >= max_matches:
                    break
            if len(matches) >= max_matches:
                break

        if not matches:
            return f"No matches for '{pattern}' in {files_searched} files."

        header = f"Found {len(matches)} match(es) across {files_searched} files"
        if len(matches) >= max_matches:
            header += f" (capped at {max_matches})"
        return header + ":\n" + "\n".join(matches)
