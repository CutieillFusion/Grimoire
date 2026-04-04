"""TaskGet tool — retrieve full details for a specific task."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext


class TaskGetInput(BaseModel):
    task_id: str = Field(description="The task ID to retrieve")


class TaskGetTool(Tool):
    name = "TaskGet"
    description = (
        "Retrieve full details for a specific task by ID. "
        "Returns subject, description, status, dependencies, and metadata."
    )
    input_schema = TaskGetInput
    is_read_only = True
    is_concurrency_safe = True

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else "TaskGet"
        return ToolSummary(label="TaskGet", detail=first)

    async def call(self, tool_input: TaskGetInput, context: ToolUseContext) -> ToolResult:
        if not context.session_id:
            return ToolResult(content="No session ID available", is_error=True)

        from grimoire.services.tasks import get_task

        task = get_task(context.session_id, tool_input.task_id)
        if not task:
            return ToolResult(content=f"Task {tool_input.task_id} not found", is_error=True)

        lines = [
            f"Task {task.id}: {task.subject}",
            f"Status: {task.status}",
            f"Description: {task.description}",
        ]
        if task.blocked_by:
            lines.append(f"Blocked by: {', '.join(task.blocked_by)}")
        if task.blocks:
            lines.append(f"Blocks: {', '.join(task.blocks)}")
        if task.metadata:
            for k, v in task.metadata.items():
                lines.append(f"{k}: {v}")

        return ToolResult(content="\n".join(lines))
