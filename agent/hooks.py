"""Hook system — pre/post tool execution hooks defined in hooks.json."""

import json
import subprocess
from pathlib import Path

from . import config

HOOKS_PATH = Path(config.FILE_SANDBOX) / ".agent" / "hooks.json"


def _load() -> dict:
    if HOOKS_PATH.exists():
        try:
            return json.loads(HOOKS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _save(hooks: dict):
    HOOKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    HOOKS_PATH.write_text(json.dumps(hooks, indent=2), encoding="utf-8")


def run_hook(phase: str, tool_name: str, arguments: dict) -> tuple[bool, str]:
    """Run a hook if defined. Returns (success, output).

    phase: 'pre' or 'post'
    If pre-hook fails (non-zero exit), tool call is blocked.
    """
    hooks = _load()
    key = f"{phase}_{tool_name}"
    if key not in hooks:
        return True, ""

    cmd_template = hooks[key]
    # Interpolate tool arguments into the command
    try:
        cmd = cmd_template.format(**arguments)
    except (KeyError, IndexError):
        cmd = cmd_template

    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=10
        )
        output = result.stdout.strip() or result.stderr.strip()
        return result.returncode == 0, output
    except subprocess.TimeoutExpired:
        return False, "[hook timed out]"
    except Exception as e:
        return False, f"[hook error: {e}]"


def list_hooks() -> dict:
    return _load()


def set_hook(key: str, command: str):
    hooks = _load()
    hooks[key] = command
    _save(hooks)


def remove_hook(key: str):
    hooks = _load()
    hooks.pop(key, None)
    _save(hooks)
