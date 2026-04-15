"""Permission system — control which tools run without prompting."""

from . import config

# Tools that require permission in "ask" mode
WRITE_TOOLS = {"write_file", "patch_file", "delete_file", "run_command", "git_commit"}

# Session-level overrides (tool name → always allowed)
_always_allowed: set[str] = set()


def get_mode() -> str:
    return config.PERMISSION_MODE


def check(tool_name: str) -> bool:
    """Check if tool is allowed. Returns True if allowed, False if denied.

    In 'auto' mode: always True.
    In 'ask' mode: prompt for write/dangerous tools.
    In 'safe' mode: prompt for ALL tools.
    """
    mode = get_mode()

    if mode == "auto":
        return True

    if tool_name in _always_allowed:
        return True

    if mode == "ask" and tool_name not in WRITE_TOOLS:
        return True

    # Need to prompt
    return _prompt_user(tool_name)


def _prompt_user(tool_name: str) -> bool:
    """Ask user for permission. Returns True if allowed."""
    try:
        resp = input(f"  \033[93m⚠ {tool_name}\033[0m — allow? [y/n/always]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False

    if resp == "always":
        _always_allowed.add(tool_name)
        return True
    return resp in ("y", "yes")


def get_always_allowed() -> set[str]:
    return _always_allowed.copy()


def reset():
    _always_allowed.clear()
