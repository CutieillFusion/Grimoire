"""The /init command — generate a GRIMOIRE.md for the project."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

INIT_PROMPT = """\
Analyze this project and generate a GRIMOIRE.md file — a concise project guide for an AI coding assistant.

Include:
1. **Project overview**: What this project does (1-2 sentences)
2. **Tech stack**: Language, frameworks, key dependencies
3. **Directory structure**: Key directories and what they contain
4. **Build & run**: How to build, test, and run the project
5. **Conventions**: Code style, naming, patterns used
6. **Key files**: The most important files to understand

Project info:
- Directory: {cwd}
- Files: {file_list}
{package_info}

Output ONLY the markdown content for GRIMOIRE.md, starting with a # heading.
"""


async def handle_init(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Generate a GRIMOIRE.md for the current project."""
    from grimoire.constants.identity import MEMORY_FILE_NAME
    from grimoire.core.message import create_user_message
    from grimoire.core.query import QueryParams, query
    from grimoire.core.tool import ToolRegistry, ToolUseContext

    grimoire_path = Path(app.cwd) / MEMORY_FILE_NAME

    if grimoire_path.exists():
        chat.info(f"{MEMORY_FILE_NAME} already exists at {grimoire_path}")
        chat.info("Delete it first if you want to regenerate.")
        return

    # Gather project info
    try:
        file_list = subprocess.run(
            [
                "find",
                ".",
                "-maxdepth",
                "3",
                "-type",
                "f",
                "-not",
                "-path",
                "./.git/*",
                "-not",
                "-path",
                "./node_modules/*",
                "-not",
                "-path",
                "./.venv/*",
                "-not",
                "-path",
                "./venv/*",
                "-not",
                "-path",
                "./__pycache__/*",
            ],
            capture_output=True,
            text=True,
            cwd=app.cwd,
            timeout=10,
        )
        files = file_list.stdout.strip()[:3000]
    except (subprocess.TimeoutExpired, FileNotFoundError):
        files = "(could not list files)"

    # Try to read package info
    package_info = ""
    for pkg_file in ["pyproject.toml", "package.json", "Cargo.toml", "go.mod"]:
        pkg_path = Path(app.cwd) / pkg_file
        if pkg_path.exists():
            content = pkg_path.read_text()[:2000]
            package_info = f"\n{pkg_file}:\n```\n{content}\n```"
            break

    chat.info("Analyzing project to generate GRIMOIRE.md...")

    prompt = INIT_PROMPT.format(cwd=app.cwd, file_list=files, package_info=package_info)

    context = ToolUseContext(cwd=app.cwd)
    params = QueryParams(
        messages=[create_user_message(prompt)],
        system_prompt="You generate concise project documentation for AI coding assistants.",
        tools=ToolRegistry(),
        provider=app.provider,
        context=context,
        max_turns=1,
    )

    text_parts: list[str] = []
    try:
        async for event in query(params):
            if event.stream_event and event.stream_event.type == "text_delta":
                text_parts.append(event.stream_event.text or "")
    except Exception as e:
        chat.error(f"Init failed: {e}")
        return

    content = "".join(text_parts).strip()
    if not content:
        chat.error("LLM returned empty content.")
        return

    grimoire_path.write_text(content + "\n")
    chat.write(chat._text(f"  [rgb(78,186,101)]Created {MEMORY_FILE_NAME}[/]", markup=True))
    chat.info(f"  {len(content)} chars written to {grimoire_path}")
