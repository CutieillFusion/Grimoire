"""Bash tool — execute shell commands."""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class BashInput(BaseModel):
    command: str = Field(description="The bash command to execute")
    timeout: int | None = Field(
        default=None,
        description="Optional timeout in milliseconds (max 600000). Default: 120000 (2 minutes).",
    )
    description: str | None = Field(
        default=None,
        description="A short description of what this command does",
    )


# Max output size to prevent huge results blowing up context
MAX_OUTPUT_CHARS = 100_000

# Commands that are safe to run in read-only / plan mode (allowlist)
READONLY_COMMANDS = {
    # File listing / inspection
    "ls",
    "tree",
    "find",
    "file",
    "stat",
    "du",
    "df",
    "wc",
    # Reading files
    "cat",
    "head",
    "tail",
    "less",
    "more",
    "strings",
    # Searching
    "grep",
    "rg",
    "ag",
    "ack",
    "locate",
    "which",
    "whereis",
    "type",
    # Git (read-only)
    "git",
    # System info
    "echo",
    "printf",
    "date",
    "pwd",
    "whoami",
    "hostname",
    "ps",
    "uname",
    "env",
    "printenv",
    "id",
    # Data processing (read-only)
    "sort",
    "uniq",
    "cut",
    "tr",
    "jq",
    "awk",
    "sed",
    # Package info
    "python",
    "node",
    "npm",
    "pip",
    "uv",
    "cargo",
    "go",
}

# Git subcommands that are read-only
READONLY_GIT_SUBCOMMANDS = {
    "status",
    "log",
    "diff",
    "branch",
    "show",
    "remote",
    "tag",
    "stash",
    "blame",
    "shortlog",
    "describe",
    "ls-files",
    "ls-tree",
    "rev-parse",
    "config",
}

# Commands that are always dangerous
WRITE_COMMANDS = {
    "rm",
    "rmdir",
    "mv",
    "cp",
    "mkdir",
    "touch",
    "chmod",
    "chown",
    "ln",
    "kill",
    "pkill",
    "killall",
    "shutdown",
    "reboot",
}


def is_command_readonly(command: str) -> bool:
    """Check if a bash command is read-only based on allowlist."""
    # Strip leading whitespace and get the base command
    cmd = command.strip()
    if not cmd:
        return True

    # Handle pipes and chains — ALL parts must be read-only
    # Split on |, &&, ||, ;
    import re

    parts = re.split(r"\s*(?:\|\||&&|[|;])\s*", cmd)

    for part in parts:
        part = part.strip()
        if not part:
            continue

        # Check for output redirection (always a write)
        if ">" in part:
            return False

        # Get the base command (first word)
        words = part.split()
        if not words:
            continue
        base = words[0]

        # Check write commands first
        if base in WRITE_COMMANDS:
            return False

        # Special handling for git — check subcommand
        if base == "git" and len(words) > 1:
            subcommand = words[1].lstrip("-")
            if subcommand not in READONLY_GIT_SUBCOMMANDS:
                return False
            continue

        # Check allowlist
        if base not in READONLY_COMMANDS:
            return False

    return True


class BashTool(Tool):
    name = "Bash"
    description = (
        "Executes a bash command and returns its output. "
        "The working directory is the project root. "
        "Commands time out after 2 minutes by default (configurable via timeout parameter)."
    )
    input_schema = BashInput

    async def call(self, tool_input: BashInput, context: ToolUseContext) -> ToolResult:
        timeout_ms = tool_input.timeout or 120_000
        timeout_ms = min(timeout_ms, 600_000)  # Cap at 10 minutes
        timeout_s = timeout_ms / 1000

        try:
            proc = await asyncio.create_subprocess_shell(
                tool_input.command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=context.cwd,
            )

            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
            except TimeoutError:
                proc.kill()
                await proc.wait()
                return ToolResult(
                    content=f"Command timed out after {timeout_s:.0f}s: {tool_input.command}",
                    is_error=True,
                )

            stdout_str = stdout.decode("utf-8", errors="replace") if stdout else ""
            stderr_str = stderr.decode("utf-8", errors="replace") if stderr else ""

            # Build result
            parts = []
            if stdout_str.strip():
                output = stdout_str
                if len(output) > MAX_OUTPUT_CHARS:
                    output = (
                        output[:MAX_OUTPUT_CHARS]
                        + f"\n... (truncated, {len(stdout_str)} total chars)"
                    )
                parts.append(output)

            if stderr_str.strip():
                stderr_output = stderr_str
                if len(stderr_output) > MAX_OUTPUT_CHARS:
                    stderr_output = stderr_output[:MAX_OUTPUT_CHARS] + "\n... (truncated)"
                parts.append(f"stderr:\n{stderr_output}")

            if proc.returncode != 0:
                parts.append(f"Exit code: {proc.returncode}")

            result = "\n".join(parts) if parts else "(no output)"

            return ToolResult(
                content=result,
                is_error=proc.returncode != 0,
            )

        except Exception as e:
            return ToolResult(content=f"Error executing command: {e}", is_error=True)
