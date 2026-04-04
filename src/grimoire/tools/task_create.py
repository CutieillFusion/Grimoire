"""TaskCreate tool — create a new task in the session task list."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext


class TaskCreateInput(BaseModel):
    subject: str = Field(description="Brief title for the task")
    description: str = Field(description="Detailed description of what needs to be done")
    metadata: dict[str, Any] | None = Field(
        default=None,
        description="Optional arbitrary metadata (e.g., priority, related_files)",
    )


class TaskCreateTool(Tool):
    name = "TaskCreate"
    description = (
        "Create a new task in the session task list. "
        "Tasks help track progress on multi-step work. "
        "Each task gets a unique ID and starts with status 'pending'."
    )
    input_schema = TaskCreateInput
    is_read_only = False
    is_concurrency_safe = False

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else "TaskCreate"
        return ToolSummary(label="TaskCreate", detail=first)

    async def call(self, tool_input: TaskCreateInput, context: ToolUseContext) -> ToolResult:
        if not context.session_id:
            return ToolResult(content="No session ID available", is_error=True)

        from grimoire.services.tasks import create_task

        task = create_task(
            session_id=context.session_id,
            subject=tool_input.subject,
            description=tool_input.description,
            metadata=tool_input.metadata,
        )
        return ToolResult(content=f"Created task {task.id}: {task.subject}")
