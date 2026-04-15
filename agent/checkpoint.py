"""Checkpoint system — save/restore full agent state."""

import json
import subprocess
from datetime import datetime
from pathlib import Path

from . import config
from . import memory

CHECKPOINT_DIR = Path(config.FILE_SANDBOX) / ".agent" / "checkpoints"


def _ensure_dir():
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


def save(conversation: list[dict], name: str = "") -> str:
    """Save a checkpoint of current state. Returns checkpoint name."""
    _ensure_dir()
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    cp_name = name or ts

    # Capture git state if in a git repo
    git_state = {}
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5,
            cwd=config.FILE_SANDBOX,
        )
        if result.returncode == 0:
            git_state["head"] = result.stdout.strip()
            result2 = subprocess.run(
                ["git", "branch", "--show-current"],
                capture_output=True, text=True, timeout=5,
                cwd=config.FILE_SANDBOX,
            )
            git_state["branch"] = result2.stdout.strip()
    except Exception:
        pass

    # Capture memory state
    mem_state = {}
    for mt in memory.MEMORY_FILES:
        mem_state[mt] = memory.read(mt)

    # Load tasks if they exist
    tasks_path = Path(config.FILE_SANDBOX) / ".agent" / "tasks.json"
    tasks = []
    if tasks_path.exists():
        try:
            tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass

    data = {
        "name": cp_name,
        "timestamp": datetime.now().isoformat(),
        "conversation": conversation,
        "memory": mem_state,
        "git": git_state,
        "tasks": tasks,
    }

    path = CHECKPOINT_DIR / f"{cp_name}.json"
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return cp_name


def restore(name: str = "") -> dict | None:
    """Restore from checkpoint. Returns checkpoint data or None."""
    _ensure_dir()

    if name:
        path = CHECKPOINT_DIR / f"{name}.json"
    else:
        # Find most recent
        files = sorted(CHECKPOINT_DIR.glob("*.json"), reverse=True)
        if not files:
            return None
        path = files[0]

    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None

    # Restore memory
    for mt, content in data.get("memory", {}).items():
        if mt in memory.MEMORY_FILES and content != memory.MEMORY_FILES[mt]["default"]:
            memory.save(mt, content)

    # Restore tasks
    tasks = data.get("tasks", [])
    if tasks:
        tasks_path = Path(config.FILE_SANDBOX) / ".agent" / "tasks.json"
        tasks_path.parent.mkdir(parents=True, exist_ok=True)
        tasks_path.write_text(json.dumps(tasks, indent=2), encoding="utf-8")

    return data


def list_checkpoints() -> list[dict]:
    """List available checkpoints."""
    _ensure_dir()
    checkpoints = []
    for f in sorted(CHECKPOINT_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            checkpoints.append({
                "name": data.get("name", f.stem),
                "timestamp": data.get("timestamp", ""),
                "messages": len(data.get("conversation", [])),
            })
        except json.JSONDecodeError:
            continue
    return checkpoints
