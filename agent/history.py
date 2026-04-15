"""Conversation persistence — auto-save on exit, load/list past sessions."""

import json
import os
from datetime import datetime
from pathlib import Path

from . import config

HISTORY_DIR = Path(config.FILE_SANDBOX) / ".agent" / "history"


def _ensure_dir():
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)


def save(conversation: list[dict], name: str = "") -> str:
    """Save conversation to a JSON file. Returns the filename."""
    _ensure_dir()
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    fname = f"{ts}_{name}.json" if name else f"{ts}.json"
    path = HISTORY_DIR / fname

    # Extract metadata
    user_msgs = [m for m in conversation if m.get("role") == "user"]
    preview = user_msgs[0]["content"][:80] if user_msgs else ""

    data = {
        "timestamp": datetime.now().isoformat(),
        "message_count": len(conversation),
        "preview": preview,
        "conversation": conversation,
    }
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return fname


def list_sessions() -> list[dict]:
    """List saved sessions sorted by date (newest first)."""
    _ensure_dir()
    sessions = []
    for f in sorted(HISTORY_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            sessions.append({
                "file": f.name,
                "timestamp": data.get("timestamp", ""),
                "message_count": data.get("message_count", 0),
                "preview": data.get("preview", ""),
            })
        except (json.JSONDecodeError, KeyError):
            continue
    return sessions


def load(filename: str) -> list[dict] | None:
    """Load a conversation from file. Returns the conversation list or None."""
    path = HISTORY_DIR / filename
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("conversation", [])
    except (json.JSONDecodeError, KeyError):
        return None


def last_session_info() -> dict | None:
    """Get info about the most recent session, if any."""
    sessions = list_sessions()
    return sessions[0] if sessions else None
