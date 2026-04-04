"""TaskUpdate tool — update task status, description, or other fields."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext


class TaskUpdateInput(BaseModel):
    task_id: str = Field(description="The task ID to update")
    subject: str | None = Field(default=None, description="New task title")
    description: str | None = Field(default=None, description="New task description")
    status: str | None = Field(
        default=None,
        description="New status: 'pending', 'in_progress', 'completed', or 'deleted'",
    )
    metadata: dict[str, Any] | None = Field(
        default=None,
        description="Metadata keys to merge. Set a key to null to remove it.",
    )


class TaskUpdateTool(Tool):
    name = "TaskUpdate"
    description = (
        "Update a task's status, subject, description, or metadata. "
        "Set status to 'in_progress' when starting work, 'completed' when done, "
        "or 'deleted' to remove the task."
    )
    input_schema = TaskUpdateInput
    is_read_only = False
    is_concurrency_safe = False

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else "TaskUpdate"
        return ToolSummary(label="TaskUpdate", detail=first)

    async def call(self, tool_input: TaskUpdateInput, context: ToolUseContext) -> ToolResult:
        if not context.session_id:
            return ToolResult(content="No session ID available", is_error=True)

        valid_statuses = {"pending", "in_progress", "completed", "deleted"}
        if tool_input.status and tool_input.status not in valid_statuses:
            return ToolResult(
                content=f"Invalid status '{tool_input.status}'. Must be one of: {', '.join(sorted(valid_statuses))}",
                is_error=True,
            )

        from grimoire.services.tasks import update_task

        fields = {}
        if tool_input.subject is not None:
            fields["subject"] = tool_input.subject
        if tool_input.description is not None:
            fields["description"] = tool_input.description
        if tool_input.status is not None:
            fields["status"] = tool_input.status
        if tool_input.metadata is not None:
            fields["metadata"] = tool_input.metadata

        task = update_task(context.session_id, tool_input.task_id, **fields)
        if not task:
            return ToolResult(content=f"Task {tool_input.task_id} not found", is_error=True)

        if task.status == "deleted":
            return ToolResult(content=f"Deleted task {task.id}: {task.subject}")

        return ToolResult(content=f"Updated task {task.id}: {task.subject} [{task.status}]")
