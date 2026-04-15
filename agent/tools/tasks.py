"""Task tracking tools — create, update, list persistent tasks."""

import json
from pathlib import Path

from .base import Tool
from .. import config

TASKS_PATH = Path(config.FILE_SANDBOX) / ".agent" / "tasks.json"


def _load() -> list[dict]:
    if TASKS_PATH.exists():
        try:
            return json.loads(TASKS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
    return []


def _save(tasks: list[dict]):
    TASKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TASKS_PATH.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


class CreateTask(Tool):
    name = "create_task"
    description = "Create a new task. Returns the task ID."

    parameters = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Task title"},
            "details": {"type": "string", "description": "Optional details"},
        },
        "required": ["title"],
    }

    def execute(self, title: str, details: str = "") -> str:
        tasks = _load()
        task_id = len(tasks) + 1
        task = {
            "id": task_id,
            "title": title,
            "details": details,
            "status": "pending",
        }
        tasks.append(task)
        _save(tasks)
        return f"Task #{task_id} created: {title}"


class UpdateTask(Tool):
    name = "update_task"
    description = "Update a task's status. Status can be: pending, in_progress, completed."

    parameters = {
        "type": "object",
        "properties": {
            "task_id": {"type": "integer", "description": "Task ID to update"},
            "status": {
                "type": "string",
                "enum": ["pending", "in_progress", "completed"],
                "description": "New status",
            },
            "details": {"type": "string", "description": "Optional updated details"},
        },
        "required": ["task_id", "status"],
    }

    def execute(self, task_id: int, status: str, details: str = "") -> str:
        tasks = _load()
        for task in tasks:
            if task["id"] == task_id:
                task["status"] = status
                if details:
                    task["details"] = details
                _save(tasks)
                return f"Task #{task_id} → {status}"
        return f"[error] Task #{task_id} not found"


class ListTasks(Tool):
    name = "list_tasks"
    description = "List all tasks with their status."

    parameters = {
        "type": "object",
        "properties": {},
    }

    def execute(self) -> str:
        tasks = _load()
        if not tasks:
            return "No tasks."
        lines = []
        icons = {"pending": "○", "in_progress": "◐", "completed": "●"}
        for t in tasks:
            icon = icons.get(t["status"], "?")
            lines.append(f"{icon} #{t['id']} [{t['status']}] {t['title']}")
            if t.get("details"):
                lines.append(f"  {t['details']}")
        return "\n".join(lines)
