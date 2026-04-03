"""Session persistence — save/load conversations as JSONL."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from grimoire.constants.identity import CONFIG_DIR_NAME
from grimoire.core.message import AssistantMessage, Message, UserMessage


def _sanitize_path(path: str) -> str:
    """Sanitize a path for use as a directory name."""
    return re.sub(r"[^\w\-.]", "_", path.strip("/"))


def get_session_dir(cwd: str) -> Path:
    """Get the session storage directory for a project."""
    sanitized = _sanitize_path(cwd)
    session_dir = Path.home() / CONFIG_DIR_NAME / "projects" / sanitized
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def new_session_id() -> str:
    """Generate a new session ID."""
    return str(uuid4())


def save_message(session_dir: Path, session_id: str, message: Message) -> None:
    """Append a message to the session JSONL file."""
    path = session_dir / f"{session_id}.jsonl"
    line = message.model_dump_json() + "\n"
    with open(path, "a") as f:
        f.write(line)


def save_messages(session_dir: Path, session_id: str, messages: list[Message]) -> None:
    """Save all messages to a session file (overwrite)."""
    path = session_dir / f"{session_id}.jsonl"
    with open(path, "w") as f:
        for msg in messages:
            f.write(msg.model_dump_json() + "\n")


def load_session(session_dir: Path, session_id: str) -> list[Message]:
    """Load messages from a session JSONL file."""
    path = session_dir / f"{session_id}.jsonl"
    if not path.exists():
        return []

    messages: list[Message] = []
    for line in path.read_text().strip().split("\n"):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            msg_type = data.get("type")
            if msg_type == "user":
                messages.append(UserMessage.model_validate(data))
            elif msg_type == "assistant":
                messages.append(AssistantMessage.model_validate(data))
        except (json.JSONDecodeError, Exception):
            continue

    return messages


@dataclass
class SessionInfo:
    """Summary info about a saved session."""

    session_id: str
    path: Path
    modified: float
    message_count: int
    first_message: str


def format_relative_time(mtime: float) -> str:
    """Format a modification timestamp as a human-readable relative time string."""
    import time

    age = time.time() - mtime
    if age < 60:
        return "just now"
    elif age < 3600:
        mins = int(age / 60)
        return f"{mins}m ago"
    elif age < 86400:
        hours = int(age / 3600)
        return f"{hours}h ago"
    elif age < 2 * 86400:
        return "yesterday"
    elif age < 7 * 86400:
        days = int(age / 86400)
        return f"{days}d ago"
    elif age < 30 * 86400:
        weeks = int(age / (7 * 86400))
        return f"{weeks}w ago"
    elif age < 365 * 86400:
        months = int(age / (30 * 86400))
        return f"{months}mo ago"
    else:
        years = int(age / (365 * 86400))
        return f"{years}y ago"


def list_sessions(session_dir: Path, limit: int = 20) -> list[SessionInfo]:
    """List recent sessions sorted by modification time."""
    sessions: list[SessionInfo] = []

    if not session_dir.exists():
        return sessions

    for path in session_dir.glob("*.jsonl"):
        try:
            stat = path.stat()
            # Read first user message for preview
            first_msg = ""
            msg_count = 0
            for line in path.open():
                msg_count += 1
                if not first_msg:
                    try:
                        data = json.loads(line)
                        if data.get("type") == "user":
                            content = data.get("content", "")
                            if isinstance(content, str):
                                first_msg = content[:80]
                    except json.JSONDecodeError:
                        pass

            sessions.append(
                SessionInfo(
                    session_id=path.stem,
                    path=path,
                    modified=stat.st_mtime,
                    message_count=msg_count,
                    first_message=first_msg or "(empty)",
                )
            )
        except OSError:
            continue

    sessions.sort(key=lambda s: s.modified, reverse=True)
    return sessions[:limit]
