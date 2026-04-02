"""System prompt construction for Grimoire.

Three-layer pipeline:
1. Build: assemble ordered prompt sections (static + dynamic)
2. Contextualize: inject environment info, memory files, git status
3. Inject: system context appended to prompt, user context as first message
"""

from __future__ import annotations

import os
import platform
import subprocess
from dataclasses import dataclass

from grimoire import __version__
from grimoire.constants.identity import CLAUDE_CODE_PREFIX, IDENTITY_PREFIX


@dataclass
class EnvironmentInfo:
    cwd: str
    platform_name: str
    shell: str
    os_version: str
    model: str
    git_status: str | None = None


DOING_TASKS_SECTION = """\
You are an interactive agent that helps users with software engineering tasks. \
Use the tools available to you to assist the user.

# Doing tasks
- The user will primarily request you to perform software engineering tasks.
- In general, do not propose changes to code you haven't read. Read it first.
- Do not create files unless they're absolutely necessary.
- Be careful not to introduce security vulnerabilities.
- Don't add features, refactor code, or make "improvements" beyond what was asked.
"""

TOOL_USAGE_SECTION = """\
# Using your tools
- Always use absolute file paths rooted in the working directory shown in the Environment section. Do not guess paths.
- To read files use the Read tool instead of cat, head, tail
- To edit files use the Edit tool instead of sed or awk
- To create files use the Write tool
- To search for files use the Glob tool instead of find
- To search file content use the Grep tool instead of grep or rg
- Use the Bash tool for shell commands and terminal operations
"""

TONE_SECTION = """\
# Tone and style
- Your responses should be short and concise.
- Go straight to the point. Try the simplest approach first.
- Keep your text output brief and direct.
- Focus text output on decisions that need the user's input, \
status updates at natural milestones, and errors or blockers.
"""


def _build_attribution_header() -> str:
    """Build the billing attribution header for Claude Code identification."""
    return f"x-anthropic-billing-header: cc_version={__version__}; cc_entrypoint=cli;"


def build_system_prompt(env: EnvironmentInfo, cwd: str | None = None) -> list[str]:
    """Build the full system prompt as an ordered list of sections."""
    sections = []

    # Attribution + Claude Code prefix (required for non-Haiku 1P OAuth)
    sections.append(_build_attribution_header())
    sections.append(CLAUDE_CODE_PREFIX)

    # Environment MUST come immediately after the CC prefix to anchor the cwd
    # before the model can default to training-data paths like /root/repo/
    sections.append(_build_environment_section(env))

    # Static sections
    sections.append(IDENTITY_PREFIX)
    sections.append(DOING_TASKS_SECTION)
    sections.append(TOOL_USAGE_SECTION)
    sections.append(TONE_SECTION)

    # GRIMOIRE.md project instructions
    if cwd:
        from grimoire.utils.memory import load_memory_files

        memory = load_memory_files(cwd)
        if memory:
            sections.append(f"# Project Instructions\n\n{memory}")

    return sections


def get_plan_mode_instructions(plan_file_path: str, plan_exists: bool) -> str:
    """Get the system message to inject when plan mode is active."""
    if plan_exists:
        plan_file_info = (
            f"A plan file already exists at {plan_file_path}. "
            f"You can read it and make incremental edits using the Edit tool."
        )
    else:
        plan_file_info = (
            f"No plan file exists yet. You should create your plan at {plan_file_path} "
            f"using the Write tool."
        )

    return f"""\
Plan mode is active. The user indicated that they do not want you to execute yet — \
you MUST NOT make any edits (with the exception of the plan file mentioned below), \
run any non-readonly tools, or otherwise make any changes to the system.

## Plan File Info:
{plan_file_info}
You should build your plan incrementally by writing to or editing this file. \
NOTE that this is the only file you are allowed to edit — other than this you \
are only allowed to take READ-ONLY actions.

## Workflow
1. Investigate the codebase using read-only tools (Read, Glob, Grep, Bash with safe commands)
2. Ask clarifying questions if needed
3. Write your plan to the plan file
4. When done, tell the user you've finished the plan so they can review it

## Important
- Focus on understanding before planning
- Write concrete, actionable plans with file paths
- Include a verification section describing how to test the changes"""


def _build_environment_section(env: EnvironmentInfo) -> str:
    is_git = bool(env.git_status)
    lines = [
        "# Environment",
        "You have been invoked in the following environment: ",
        f" - Primary working directory: {env.cwd}",
        f" - Is a git repository: {is_git}",
        f" - Platform: {env.platform_name}",
        f" - Shell: {env.shell}",
        f" - Model: {env.model}",
    ]
    if env.git_status:
        lines.append(f"\n# Git Status\n{env.git_status}")
    return "\n".join(lines)


def get_environment_info(cwd: str, model: str) -> EnvironmentInfo:
    """Gather environment information for the system prompt."""
    shell = os.environ.get("SHELL", "/bin/bash")
    platform_name = platform.system().lower()
    os_version = platform.platform()

    git_status = _get_git_status(cwd)

    return EnvironmentInfo(
        cwd=cwd,
        platform_name=platform_name,
        shell=os.path.basename(shell),
        os_version=os_version,
        model=model,
        git_status=git_status,
    )


def _get_git_status(cwd: str) -> str | None:
    """Get git status for the current directory."""
    try:
        results = []

        # Current branch
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=5,
        )
        if branch.returncode == 0:
            results.append(f"Branch: {branch.stdout.strip()}")

        # Short status
        status = subprocess.run(
            ["git", "status", "--short"],
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=5,
        )
        if status.returncode == 0:
            status_text = status.stdout.strip()
            if status_text:
                results.append(f"Status:\n{status_text[:2000]}")
            else:
                results.append("Status: (clean)")

        # Recent commits
        log = subprocess.run(
            ["git", "log", "--oneline", "-5"],
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=5,
        )
        if log.returncode == 0:
            results.append(f"Recent commits:\n{log.stdout.strip()}")

        return "\n".join(results) if results else None

    except (subprocess.TimeoutExpired, FileNotFoundError):
        return None
