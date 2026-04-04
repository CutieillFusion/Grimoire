"""TaskList tool — list all tasks with their current status."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext


class TaskListInput(BaseModel):
    pass


class TaskListTool(Tool):
    name = "TaskList"
    description = (
        "List all tasks in the session task list with their current status. "
        "Returns compact summaries (id, subject, status). "
        "Use TaskGet for full details on a specific task."
    )
    input_schema = TaskListInput
    is_read_only = True
    is_concurrency_safe = True

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else "TaskList"
        return ToolSummary(label="TaskList", detail=first)

    async def call(self, tool_input: TaskListInput, context: ToolUseContext) -> ToolResult:
        if not context.session_id:
            return ToolResult(content="No session ID available", is_error=True)

        from grimoire.services.tasks import list_tasks

        tasks = list_tasks(context.session_id)
        if not tasks:
            return ToolResult(content="No tasks found.")

        lines = [f"{len(tasks)} task(s):\n"]
        for t in tasks:
            status_icon = {"pending": "○", "in_progress": "◑", "completed": "●"}.get(
                t.status, "?"
            )
            blocked = f" [blocked by {', '.join(t.blocked_by)}]" if t.blocked_by else ""
            lines.append(f"  {status_icon} [{t.id}] {t.subject} ({t.status}){blocked}")

        return ToolResult(content="\n".join(lines))
