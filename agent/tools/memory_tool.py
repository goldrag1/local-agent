"""Memory tools — read, write, and append to persistent memory."""

from .base import Tool, validate_string
from .. import memory


class ReadMemoryTool(Tool):
    name = "read_memory"
    description = "Read a memory store: rules (persistent preferences), memory (learned facts), project (project context), or scratchpad (temp notes)."
    parameters = {
        "type": "object",
        "properties": {
            "type": {
                "type": "string",
                "enum": ["rules", "memory", "project", "scratchpad"],
                "description": "Which memory to read",
            },
        },
        "required": ["type"],
    }

    def execute(self, type: str) -> str:
        return memory.read(type)


class SaveMemoryTool(Tool):
    name = "save_memory"
    description = "Save a fact, rule, or note to persistent memory. Use 'rules' for user preferences, 'memory' for learned facts, 'project' for project context, 'scratchpad' for temp notes."
    parameters = {
        "type": "object",
        "properties": {
            "type": {
                "type": "string",
                "enum": ["rules", "memory", "project", "scratchpad"],
                "description": "Which memory store",
            },
            "content": {
                "type": "string",
                "description": "Text to append (added to end of existing content)",
            },
        },
        "required": ["type", "content"],
    }

    def execute(self, type: str, content: str) -> str:
        validate_string(content, "content", max_len=5000)
        return memory.append(type, content)


class OverwriteMemoryTool(Tool):
    name = "overwrite_memory"
    description = "Replace entire content of a memory store. Use save_memory to append instead."
    parameters = {
        "type": "object",
        "properties": {
            "type": {
                "type": "string",
                "enum": ["rules", "memory", "project", "scratchpad"],
                "description": "Which memory store to overwrite",
            },
            "content": {
                "type": "string",
                "description": "New content (replaces everything)",
            },
        },
        "required": ["type", "content"],
    }

    def execute(self, type: str, content: str) -> str:
        validate_string(content, "content", max_len=10000)
        return memory.write(type, content)
