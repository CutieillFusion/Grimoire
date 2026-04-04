"""File-backed task state management for the session task list."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from grimoire.constants.identity import CONFIG_DIR_NAME

TASKS_DIR = "tasks"


@dataclass
class Task:
    id: str
    subject: str
    description: str
    status: str = "pending"  # pending | in_progress | completed
    blocks: list[str] = field(default_factory=list)
    blocked_by: list[str] = field(default_factory=list)
    metadata: dict[str, Any] | None = None


@dataclass
class TaskSummary:
    id: str
    subject: str
    status: str
    blocked_by: list[str]


def _tasks_dir(session_id: str) -> Path:
    d = Path.home() / CONFIG_DIR_NAME / TASKS_DIR / session_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _task_path(session_id: str, task_id: str) -> Path:
    return _tasks_dir(session_id) / f"{task_id}.json"


def _highwatermark_path(session_id: str) -> Path:
    return _tasks_dir(session_id) / "highwatermark"


def _next_id(session_id: str) -> str:
    hw_path = _highwatermark_path(session_id)
    if hw_path.exists():
        current = int(hw_path.read_text().strip())
    else:
        current = 0
    next_val = current + 1
    hw_path.write_text(str(next_val))
    return str(next_val)


def _save_task(session_id: str, task: Task) -> None:
    path = _task_path(session_id, task.id)
    path.write_text(json.dumps(asdict(task), indent=2))


def _load_task(session_id: str, task_id: str) -> Task | None:
    path = _task_path(session_id, task_id)
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return Task(**data)


def create_task(
    session_id: str,
    subject: str,
    description: str,
    metadata: dict[str, Any] | None = None,
) -> Task:
    task_id = _next_id(session_id)
    task = Task(
        id=task_id,
        subject=subject,
        description=description,
        metadata=metadata,
    )
    _save_task(session_id, task)
    return task


def get_task(session_id: str, task_id: str) -> Task | None:
    return _load_task(session_id, task_id)


def list_tasks(session_id: str) -> list[TaskSummary]:
    d = _tasks_dir(session_id)
    summaries = []
    for path in sorted(d.glob("*.json"), key=lambda p: int(p.stem)):
        data = json.loads(path.read_text())
        summaries.append(
            TaskSummary(
                id=data["id"],
                subject=data["subject"],
                status=data["status"],
                blocked_by=data.get("blocked_by", []),
            )
        )
    return summaries


def update_task(session_id: str, task_id: str, **fields: Any) -> Task | None:
    task = _load_task(session_id, task_id)
    if not task:
        return None

    # Handle deletion
    if fields.get("status") == "deleted":
        path = _task_path(session_id, task_id)
        path.unlink(missing_ok=True)
        task.status = "deleted"
        return task

    for key, value in fields.items():
        if value is not None and hasattr(task, key):
            setattr(task, key, value)

    _save_task(session_id, task)
    return task


def delete_task(session_id: str, task_id: str) -> bool:
    path = _task_path(session_id, task_id)
    if path.exists():
        path.unlink()
        return True
    return False
