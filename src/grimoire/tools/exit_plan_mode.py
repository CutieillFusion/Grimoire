"""ExitPlanMode tool — let the LLM present the plan for user approval and exit plan mode."""

from __future__ import annotations

from pydantic import BaseModel

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class ExitPlanModeInput(BaseModel):
    """No input needed — this tool triggers plan approval."""

    pass


class ExitPlanModeTool(Tool):
    name = "ExitPlanMode"
    description = (
        "Exit plan mode by presenting the plan for user approval. "
        "Call this when you have finished writing your plan to the plan file and are ready for the user to review it. "
        "The user will be shown the plan and asked to approve, reject, or continue editing. "
        "Only works when plan mode is active."
    )
    input_schema = ExitPlanModeInput
    is_read_only = True
    is_concurrency_safe = False

    async def call(self, tool_input: ExitPlanModeInput, context: ToolUseContext) -> ToolResult:
        from grimoire.core.permission import PermissionMode

        # Validate we're in plan mode
        if context.permission_mode != PermissionMode.PLAN:
            return ToolResult(
                content=f"Cannot exit plan mode — currently in {context.permission_mode.value} mode, not plan mode.",
                is_error=True,
            )

        if not context.mode_change_callback:
            return ToolResult(
                content="Cannot exit plan mode — no mode change handler available.",
                is_error=True,
            )

        result = await context.mode_change_callback("exit_plan")
        return ToolResult(content=result)
