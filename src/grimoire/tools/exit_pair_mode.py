"""ExitPairMode tool — let the LLM transition from pair mode to plan mode."""

from __future__ import annotations

from pydantic import BaseModel

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class ExitPairModeInput(BaseModel):
    """No input needed — this tool simply signals the transition."""

    pass


class ExitPairModeTool(Tool):
    name = "ExitPairMode"
    description = (
        "Exit pair mode and transition to plan mode. "
        "Call this when you have finished investigating the codebase and the user is ready to plan. "
        "Only works when pair mode is active."
    )
    input_schema = ExitPairModeInput
    is_read_only = True
    is_concurrency_safe = False

    async def call(self, tool_input: ExitPairModeInput, context: ToolUseContext) -> ToolResult:
        from grimoire.core.permission import PermissionMode

        # Validate we're in pair mode
        if context.permission_mode != PermissionMode.PAIR:
            return ToolResult(
                content=f"Cannot exit pair mode — currently in {context.permission_mode.value} mode, not pair mode.",
                is_error=True,
            )

        if not context.mode_change_callback:
            return ToolResult(
                content="Cannot exit pair mode — no mode change handler available.",
                is_error=True,
            )

        result = await context.mode_change_callback("exit_pair")
        return ToolResult(content=result)
