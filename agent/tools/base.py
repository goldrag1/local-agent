"""Base class for all tools. Subclass this to add new tools."""

from abc import ABC, abstractmethod
from typing import Any


class Tool(ABC):
    """A tool the agent can call.

    To create a new tool:
      1. Create a file in agent/tools/ (e.g., my_tool.py)
      2. Subclass Tool
      3. Implement name, description, parameters, and execute()
      4. That's it — the registry auto-discovers it.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool name (used in function calls)."""

    @property
    @abstractmethod
    def description(self) -> str:
        """One-line description shown to the model."""

    @property
    @abstractmethod
    def parameters(self) -> dict:
        """JSON Schema for the tool's parameters."""

    @abstractmethod
    def execute(self, **kwargs) -> str:
        """Run the tool with validated arguments. Return a result string."""

    @property
    def schema(self) -> dict:
        """Ollama-compatible tool schema. Auto-generated from properties."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def validate_string(value: Any, name: str, max_len: int = 200) -> None:
    """Shared validation: reject non-strings, empty, or overly long inputs."""
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string, got {type(value).__name__}")
    if not value.strip():
        raise ValueError(f"{name} cannot be empty")
    if len(value) > max_len:
        raise ValueError(f"{name} exceeds max length {max_len}")


def http_get_json(url: str) -> dict:
    """Shared HTTP GET helper."""
    import json
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "GemmaAgent/1.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))
