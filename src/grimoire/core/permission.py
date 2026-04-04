"""Permission system — control what tools can do."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from grimoire.core.tool import PermissionResult, Tool, ToolUseContext


class PermissionMode(StrEnum):
    DEFAULT = "default"  # Ask for write operations
    ACCEPT_EDITS = "accept edits"  # Auto-approve file edits + filesystem bash
    PLAN = "plan"  # Read-only, deny writes (except plan file)
    PAIR = "pair"  # Read-only investigation mode
    AUTO = "auto"  # Allow everything


# Tools that are always allowed regardless of mode
ALWAYS_ALLOWED_TOOLS = {
    "Read", "Glob", "Grep", "TaskCreate", "TaskGet", "TaskList", "TaskUpdate",
    "SymbolSearch", "GetSnippet", "ArchOverview",
}

# Bash commands auto-allowed in accept_edits mode (filesystem operations)
ACCEPT_EDITS_BASH_COMMANDS = {"mkdir", "touch", "rm", "rmdir", "mv", "cp", "sed"}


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

    # Accept edits mode: auto-approve file edits + filesystem bash commands
    if mode == PermissionMode.ACCEPT_EDITS:
        # Auto-allow Write and Edit tools (file edits)
        if tool.name in ("Write", "Edit"):
            return PermissionResult(allowed=True)

        # Auto-allow filesystem bash commands
        if tool.name == "Bash" and hasattr(tool_input, "command"):
            if _is_accept_edits_bash_allowed(tool_input.command):
                return PermissionResult(allowed=True)

        # Fall through to default behavior (ask user) for everything else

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

    # Pair mode denies all writes (read-only investigation)
    if mode == PermissionMode.PAIR:
        return PermissionResult(
            allowed=False,
            reason="Pair mode is active — write operations are disabled. Use read-only tools to investigate.",
        )

    # Check "always allow" rules from this session
    if always_allow and tool.name in always_allow:
        return PermissionResult(allowed=True)

    # Default mode (and accept_edits fallthrough): ask the user via the callback
    if context.permission_callback:
        return await context.permission_callback(tool, tool_input, warning=warning)

    # No callback — deny by default for write operations (fail-closed)
    return PermissionResult(
        allowed=False,
        reason="No permission handler available for write operation.",
    )


def _is_accept_edits_bash_allowed(command: str) -> bool:
    """Check if a bash command is auto-allowed in accept_edits mode.

    Allows filesystem operations: mkdir, touch, rm, rmdir, mv, cp, sed -i.
    Handles pipes/chains — ALL parts must be allowed.
    """
    import re

    cmd = command.strip()
    if not cmd:
        return False

    parts = re.split(r"\s*(?:\|\||&&|[|;])\s*", cmd)

    for part in parts:
        part = part.strip()
        if not part:
            continue

        words = part.split()
        if not words:
            continue
        base = words[0]

        if base == "sed":
            # Only allow sed -i (in-place file editing)
            if "-i" not in words and "--in-place" not in words:
                return False
            continue

        if base not in ACCEPT_EDITS_BASH_COMMANDS:
            return False

    return True
