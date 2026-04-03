"""Permission system — control what tools can do."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from grimoire.core.tool import PermissionResult, Tool, ToolUseContext


class PermissionMode(StrEnum):
    DEFAULT = "default"  # Ask for write operations
    AUTO = "auto"  # Allow everything
    PLAN = "plan"  # Read-only, deny writes


# Tools that are always allowed regardless of mode
ALWAYS_ALLOWED_TOOLS = {"Read", "Glob", "Grep"}


async def check_tool_permission(
    tool: Tool,
    tool_input: Any,
    context: ToolUseContext,
    mode: PermissionMode = PermissionMode.DEFAULT,
    always_allow: set[str] | None = None,
    warning: str | None = None,
) -> PermissionResult:
    """Check if a tool use should be allowed."""
    # Read-only tools are always allowed
    if tool.is_read_only or tool.name in ALWAYS_ALLOWED_TOOLS:
        return PermissionResult(allowed=True)

    # For Bash, check if the specific command is read-only
    if tool.name == "Bash" and hasattr(tool_input, "command"):
        from grimoire.tools.bash import is_command_readonly

        if is_command_readonly(tool_input.command):
            return PermissionResult(allowed=True)

    # Auto mode allows everything
    if mode == PermissionMode.AUTO:
        return PermissionResult(allowed=True)

    # Plan mode denies all writes EXCEPT the plan file
    if mode == PermissionMode.PLAN:
        # Check if this is a write to the plan file (the one exception)
        if tool.name in ("Write", "Edit") and hasattr(tool_input, "file_path"):
            from grimoire.utils.plans import is_plan_file

            session_id = getattr(context, "session_id", None)
            if session_id and is_plan_file(tool_input.file_path, session_id):
                return PermissionResult(allowed=True)

        return PermissionResult(
            allowed=False,
            reason="Plan mode is active — write operations are disabled.",
        )

    # Check "always allow" rules from this session
    if always_allow and tool.name in always_allow:
        return PermissionResult(allowed=True)

    # Default mode: ask the user via the callback
    if context.permission_callback:
        return await context.permission_callback(tool, tool_input, warning=warning)

    # No callback — deny by default for write operations (fail-closed)
    return PermissionResult(
        allowed=False,
        reason="No permission handler available for write operation.",
    )
