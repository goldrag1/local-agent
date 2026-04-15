"""Auto-discovery tool registry.

Scans all .py files in this directory, finds Tool subclasses,
and registers them. To add a new tool: drop a .py file here
with a class that extends Tool. Nothing else to edit.
"""

import importlib
import inspect
import pkgutil
from pathlib import Path

from .base import Tool

_registry: dict[str, Tool] = {}


def _discover():
    """Walk this package and register every Tool subclass."""
    pkg_path = Path(__file__).parent
    for info in pkgutil.iter_modules([str(pkg_path)]):
        if info.name == "base":
            continue
        module = importlib.import_module(f".{info.name}", package=__name__)
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, Tool) and obj is not Tool:
                instance = obj()
                _registry[instance.name] = instance


def get_all() -> dict[str, Tool]:
    """Return {name: Tool} for all discovered tools."""
    if not _registry:
        _discover()
    return _registry


def get_schemas() -> list[dict]:
    """Return Ollama-compatible tool schemas for all tools."""
    return [t.schema for t in get_all().values()]


def get_names() -> list[str]:
    """Return sorted list of tool names."""
    return sorted(get_all().keys())
