"""Persistent memory system — rules, project context, and learned facts.

Memory lives in ~/agent-workspace/.agent/ as markdown files.
Loaded into system prompt on startup. Tools let the model read/write memory.
"""

import os
import pathlib
from . import config

MEMORY_DIR = os.path.join(config.FILE_SANDBOX, ".agent")

MEMORY_FILES = {
    "rules": {
        "file": "rules.md",
        "description": "Persistent rules and preferences. Survives across sessions.",
        "default": "# Rules\n\n_No rules set yet. The agent will add rules as you provide them._\n",
    },
    "memory": {
        "file": "memory.md",
        "description": "Facts and learnings the agent remembers across sessions.",
        "default": "# Memory\n\n_Nothing remembered yet._\n",
    },
    "project": {
        "file": "project.md",
        "description": "Current project context — goals, architecture, tech stack.",
        "default": "# Project Context\n\n_No project context set. Tell the agent about your project._\n",
    },
    "scratchpad": {
        "file": "scratchpad.md",
        "description": "Temporary notes for the current task. Cleared on /clear.",
        "default": "# Scratchpad\n\n",
    },
}


def ensure_dir():
    """Create the .agent directory if it doesn't exist."""
    pathlib.Path(MEMORY_DIR).mkdir(parents=True, exist_ok=True)


def _path(memory_type: str) -> pathlib.Path:
    """Get the full path for a memory file."""
    info = MEMORY_FILES.get(memory_type)
    if not info:
        raise ValueError(f"Unknown memory type: {memory_type}")
    return pathlib.Path(MEMORY_DIR) / info["file"]


def read(memory_type: str) -> str:
    """Read a memory file. Returns default content if not exists."""
    ensure_dir()
    info = MEMORY_FILES.get(memory_type)
    if not info:
        return f"Unknown memory type: {memory_type}"

    path = _path(memory_type)
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return info["default"]


def write(memory_type: str, content: str) -> str:
    """Write/overwrite a memory file."""
    ensure_dir()
    path = _path(memory_type)
    path.write_text(content, encoding="utf-8")
    return f"Updated {memory_type} ({len(content)} chars)."


def append(memory_type: str, entry: str) -> str:
    """Append an entry to a memory file."""
    ensure_dir()
    current = read(memory_type)
    updated = current.rstrip() + "\n\n" + entry.strip() + "\n"
    return write(memory_type, updated)


def load_all_for_prompt() -> str:
    """Load all memory files into a single string for the system prompt."""
    ensure_dir()
    sections = []

    for mem_type, info in MEMORY_FILES.items():
        content = read(mem_type)
        # Skip empty/default memories
        if content.strip() == info["default"].strip():
            continue
        sections.append(f"### {mem_type.upper()} ({info['file']})\n{content.strip()}")

    if not sections:
        return ""

    return "\n\n## Agent Memory\n\n" + "\n\n---\n\n".join(sections) + "\n"


def clear_scratchpad() -> str:
    """Reset scratchpad to default."""
    return write("scratchpad", MEMORY_FILES["scratchpad"]["default"])
