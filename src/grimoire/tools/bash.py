"""Bash tool — execute shell commands."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from pydantic import BaseModel, Field

from grimoire.constants.limits import MAX_TOOL_RESULT_CHARS
from grimoire.core.tool import PermissionResult, Tool, ToolResult, ToolSummary, ToolUseContext
from grimoire.tools.bash_security import is_command_safe
from grimoire.tools.bash_semantics import interpret_command_result
from grimoire.tools.bash_warnings import get_destructive_warning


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


# ── Read-only command validation ─────────────────────────────────────────────

# Simple commands that are always read-only (no flag validation needed).
# These commands cannot write files, execute code, or make network requests
# regardless of their arguments.
READONLY_COMMANDS = {
    # File listing / inspection
    "ls",
    "tree",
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
    "hexdump",
    "od",
    "nl",
    "tac",
    "rev",
    # Searching
    "grep",
    "rg",
    "ag",
    "ack",
    "locate",
    "which",
    "whereis",
    "type",
    # System info
    "echo",
    "printf",
    "pwd",
    "whoami",
    "hostname",
    "ps",
    "uname",
    "id",
    "free",
    "uptime",
    "cal",
    "nproc",
    "locale",
    "groups",
    "arch",
    # Data processing (read-only)
    "sort",
    "uniq",
    "cut",
    "tr",
    "jq",
    "awk",
    "column",
    "paste",
    "fold",
    "expand",
    "unexpand",
    "fmt",
    "comm",
    "cmp",
    "numfmt",
    # Path information
    "basename",
    "dirname",
    "realpath",
    "readlink",
    # File comparison
    "diff",
    # Checksums
    "sha256sum",
    "sha1sum",
    "md5sum",
    # Misc safe
    "true",
    "false",
    "sleep",
    "which",
    "type",
    "expr",
    "test",
    "seq",
    "date",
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

# Git subcommands that are write operations
WRITE_GIT_SUBCOMMANDS = {
    "push",
    "commit",
    "merge",
    "rebase",
    "reset",
    "checkout",
    "cherry-pick",
    "revert",
    "pull",
    "fetch",
    "clone",
    "add",
    "rm",
    "mv",
    "init",
    "clean",
    "restore",
    "switch",
    # Note: "stash" is handled specially in _is_git_command_readonly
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

# Commands that typically produce no stdout on success
SILENT_COMMANDS = {
    "mv",
    "cp",
    "rm",
    "mkdir",
    "rmdir",
    "chmod",
    "chown",
    "chgrp",
    "touch",
    "ln",
    "cd",
    "export",
    "unset",
    "wait",
}

# ── Flag-level validation for commonly used commands ─────────────────────────

# Maps "command subcommand" -> set of safe flags.
# A flag value of "none" means boolean flag; "arg" means it takes an argument.
# If a command is here, ALL its flags must be in the safe set to auto-allow.

GIT_SAFE_FLAGS: dict[str, set[str]] = {
    "git status": {
        "-s",
        "--short",
        "-b",
        "--branch",
        "--porcelain",
        "--long",
        "-u",
        "--untracked-files",
        "-z",
        "--ignored",
        "--column",
        "--no-column",
    },
    "git diff": {
        "--stat",
        "--name-only",
        "--name-status",
        "--shortstat",
        "--cached",
        "--staged",
        "--no-index",
        "--diff-filter",
        "--numstat",
        "-p",
        "--patch",
        "-U",
        "--unified",
        "--color",
        "--no-color",
        "-w",
        "--ignore-all-space",
        "--ignore-space-change",
        "-b",
        "--word-diff",
        "--check",
        "--summary",
        "--compact-summary",
        "-R",
        "--relative",
        "--src-prefix",
        "--dst-prefix",
    },
    "git log": {
        "-n",
        "--max-count",
        "--oneline",
        "--graph",
        "--all",
        "--author",
        "--since",
        "--until",
        "--after",
        "--before",
        "--grep",
        "--format",
        "--pretty",
        "--abbrev-commit",
        "--stat",
        "--shortstat",
        "--name-only",
        "--name-status",
        "--no-merges",
        "--merges",
        "--first-parent",
        "--decorate",
        "--no-decorate",
        "--color",
        "--no-color",
        "-p",
        "--patch",
        "--reverse",
        "--follow",
    },
    "git show": {
        "--stat",
        "--name-only",
        "--name-status",
        "--format",
        "--pretty",
        "--abbrev-commit",
        "--no-patch",
        "-p",
        "--patch",
        "--color",
        "--no-color",
    },
    "git blame": {
        "-L",
        "-e",
        "--show-email",
        "-w",
        "--show-name",
        "-s",
        "--no-progress",
        "--color-lines",
        "--color-by-age",
        "-p",
        "--porcelain",
        "--line-porcelain",
    },
    "git branch": {
        "-a",
        "--all",
        "-r",
        "--remotes",
        "-l",
        "--list",
        "-v",
        "--verbose",
        "-vv",
        "--contains",
        "--no-contains",
        "--merged",
        "--no-merged",
        "--sort",
        "--format",
        "--color",
        "--no-color",
        "--column",
        "--no-column",
    },
    "git remote": {
        "-v",
        "--verbose",
    },
    "git tag": {
        "-l",
        "--list",
        "-n",
        "--sort",
        "--format",
        "--contains",
        "--no-contains",
        "--merged",
        "--no-merged",
        "--color",
        "--no-color",
        "--column",
        "--no-column",
    },
    "git stash": {
        # Only "git stash list" and "git stash show" are read-only
        # Other stash operations (push, pop, drop, clear) are writes
    },
    "git ls-files": {
        "-c",
        "--cached",
        "-d",
        "--deleted",
        "-m",
        "--modified",
        "-o",
        "--others",
        "-i",
        "--ignored",
        "-s",
        "--stage",
        "-z",
        "--exclude",
        "--exclude-from",
        "--exclude-per-directory",
        "--full-name",
        "--error-unmatch",
    },
    "git rev-parse": {
        "--short",
        "--verify",
        "--abbrev-ref",
        "--show-toplevel",
        "--show-cdup",
        "--git-dir",
        "--is-inside-work-tree",
        "--is-bare-repository",
    },
    "git config": {
        "--get",
        "--get-all",
        "--list",
        "-l",
        "--local",
        "--global",
        "--system",
        "--show-origin",
        "--show-scope",
    },
}

# find: block -exec, -execdir, -ok, -okdir, -delete, -fprint
FIND_DANGEROUS_FLAGS = {
    "-exec",
    "-execdir",
    "-ok",
    "-okdir",
    "-delete",
    "-fprint",
    "-fprint0",
    "-fls",
    "-fprintf",
}


def _is_git_flag_safe(word: str, safe_flags: set[str]) -> bool:
    """Check if a single git flag is in the safe set.

    Handles:
    - Exact match: --stat, -n
    - --flag=value form: --format='%H %s'
    - Combined short flags: -sb → checks -s and -b individually
    - Numeric short flags: -5 → allowed (shorthand for -n 5)
    """
    # --flag=value → check --flag part
    if word.startswith("--"):
        flag = word.split("=")[0]
        return flag in safe_flags

    # Numeric shorthand like -5, -10 (e.g., git log -5 = git log -n 5)
    if re.match(r"^-\d+$", word):
        return True

    # Single short flag: -n, -v
    if len(word) == 2:
        return word in safe_flags

    # Combined short flags: -sb → check -s and -b
    if len(word) > 2 and not word.startswith("--"):
        return all(f"-{c}" in safe_flags for c in word[1:])

    return word in safe_flags


def _is_git_command_readonly(words: list[str]) -> bool:
    """Check if a git command is read-only using flag-level validation."""
    if len(words) < 2:
        return False

    subcommand = words[1].lstrip("-")

    # Special case: "git stash" — check sub-subcommand before write check
    if subcommand == "stash":
        if len(words) == 2:
            return True  # bare "git stash" shows stash list
        stash_sub = words[2]
        return stash_sub in ("list", "show")

    # Explicit write subcommands
    if subcommand in WRITE_GIT_SUBCOMMANDS:
        return False

    # Check if we have flag-level rules
    key = f"git {subcommand}"
    if key in GIT_SAFE_FLAGS:
        safe_flags = GIT_SAFE_FLAGS[key]

        # Special case: "git config" is only read-only with --get/--list
        if subcommand == "config":
            has_read_flag = any(w in ("--get", "--get-all", "--list", "-l") for w in words[2:])
            has_set_intent = len(words) > 3 and not any(w.startswith("-") for w in words[2:4])
            if not has_read_flag and has_set_intent:
                return False

        # Check all flags are in safe set; skip positional args and --
        for word in words[2:]:
            if word == "--":
                break  # end of flags
            if word.startswith("-"):
                if not _is_git_flag_safe(word, safe_flags):
                    return False
            # Non-flag args (paths, refs like HEAD~1) are fine — they're positional

        return True

    # Fall back to the subcommand allowlist
    return subcommand in READONLY_GIT_SUBCOMMANDS


def _is_find_readonly(words: list[str]) -> bool:
    """Check if a find command is read-only (no -exec, -delete, etc.)."""
    for word in words[1:]:
        if word in FIND_DANGEROUS_FLAGS:
            return False
    return True


def is_command_readonly(command: str) -> bool:
    """Check if a bash command is read-only based on allowlist + flag validation."""
    cmd = command.strip()
    if not cmd:
        return True

    # Handle pipes and chains — ALL parts must be read-only
    parts = re.split(r"\s*(?:\|\||&&|[|;])\s*", cmd)

    for part in parts:
        part = part.strip()
        if not part:
            continue

        # Check for output redirection (always a write)
        # Allow stderr-to-null redirections (2>/dev/null, 2>&1) as they're harmless
        if ">" in part and ">(" not in part:
            stripped_redirects = re.sub(r"\d*>\s*/dev/null", "", part)
            stripped_redirects = re.sub(r"\d*>&\d+", "", stripped_redirects)
            if ">" in stripped_redirects and ">(" not in stripped_redirects:
                return False

        words = part.split()
        if not words:
            continue
        base = words[0]

        # Check write commands first
        if base in WRITE_COMMANDS:
            return False

        # Special handling for git — flag-level validation
        if base == "git":
            if not _is_git_command_readonly(words):
                return False
            continue

        # Special handling for find — block dangerous flags
        if base == "find":
            if not _is_find_readonly(words):
                return False
            continue

        # Check simple allowlist
        if base not in READONLY_COMMANDS:
            return False

    return True


def _strip_empty_lines(content: str) -> str:
    """Strip leading/trailing lines that contain only whitespace."""
    lines = content.split("\n")
    start = 0
    while start < len(lines) and lines[start].strip() == "":
        start += 1
    end = len(lines) - 1
    while end >= 0 and lines[end].strip() == "":
        end -= 1
    if start > end:
        return ""
    return "\n".join(lines[start : end + 1])


def _is_silent_command(command: str) -> bool:
    """Check if a command typically produces no stdout on success."""
    parts = re.split(r"\s*(?:\|\||&&|[|;])\s*", command.strip())
    for part in parts:
        words = part.strip().split()
        if not words:
            continue
        if words[0] not in SILENT_COMMANDS:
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

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        cmd = tool_input.get("command", "")
        if len(cmd) > 80:
            cmd = cmd[:77] + "..."
        lines = result.strip().split("\n") if result else []
        preview = lines[:4]
        remaining = len(lines) - 4
        if remaining > 0:
            preview.append(f"… +{remaining} lines")
        return ToolSummary(name="Bash", context=cmd, preview_lines=preview if result.strip() else [])

    async def check_permissions(
        self, tool_input: BashInput, context: ToolUseContext
    ) -> PermissionResult:
        """Check bash command permissions with security analysis."""
        # Check for dangerous shell patterns (command substitution, etc.)
        safe, reason = is_command_safe(tool_input.command)
        if not safe:
            return PermissionResult(
                allowed=False,
                reason=f"Security: {reason}. This command requires approval.",
            )

        # Check for destructive command warnings (informational)
        warning = get_destructive_warning(tool_input.command)
        if warning:
            return PermissionResult(allowed=True, warning=warning)

        return PermissionResult(allowed=True)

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

            # Interpret exit code semantically
            is_error, semantic_message = interpret_command_result(
                tool_input.command, proc.returncode, stdout_str, stderr_str
            )

            # Build result
            parts = []
            if stdout_str.strip():
                output = _strip_empty_lines(stdout_str)
                if len(output) > MAX_TOOL_RESULT_CHARS:
                    output = (
                        output[:MAX_TOOL_RESULT_CHARS]
                        + f"\n... (truncated, {len(stdout_str)} total chars)"
                    )
                parts.append(output)

            if stderr_str.strip():
                stderr_output = stderr_str
                if len(stderr_output) > MAX_TOOL_RESULT_CHARS:
                    stderr_output = stderr_output[:MAX_TOOL_RESULT_CHARS] + "\n... (truncated)"
                parts.append(f"stderr:\n{stderr_output}")

            # Add semantic interpretation if present
            if semantic_message:
                parts.append(semantic_message)

            if is_error and proc.returncode != 0:
                parts.append(f"Exit code: {proc.returncode}")

            if not parts:
                # Show "Done" for commands that are expected to be silent
                if _is_silent_command(tool_input.command):
                    result = "Done"
                else:
                    result = "(no output)"
            else:
                result = "\n".join(parts)

            return ToolResult(
                content=result,
                is_error=is_error,
            )

        except Exception as e:
            return ToolResult(content=f"Error executing command: {e}", is_error=True)
