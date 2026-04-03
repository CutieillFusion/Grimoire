"""The /init command — generate a GRIMOIRE.md for the project."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

INIT_PROMPT = """\
Please analyze this codebase and create a GRIMOIRE.md file, which will be given to future \
instances of Grimoire to operate in this repository.

What to add:
1. Commands that will be commonly used, such as how to build, lint, and run tests. Include \
the necessary commands to develop in this codebase, such as how to run a single test.
2. High-level code architecture and structure so that future instances can be productive more \
quickly. Focus on the "big picture" architecture that requires reading multiple files to understand.

Usage notes:
- If there's already a GRIMOIRE.md, suggest improvements to it.
- When you make the initial GRIMOIRE.md, do not repeat yourself and do not include obvious \
instructions like "Provide helpful error messages to users", "Write unit tests for all new \
utilities", "Never include sensitive information (API keys, tokens) in code or commits".
- Avoid listing every component or file structure that can be easily discovered.
- Don't include generic development practices.
- If there is a README.md, make sure to include the important parts.
- Do not make up information such as "Common Development Tasks", "Tips for Development", \
"Support and Documentation" unless this is expressly included in other files that you read.
- Be sure to prefix the file with the following text:

```
# GRIMOIRE.md

This file provides guidance to Grimoire when working with code in this repository.
```
"""


async def handle_init(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Generate a GRIMOIRE.md for the current project using the agentic loop."""
    from grimoire.constants.identity import MEMORY_FILE_NAME
    from grimoire.core.message import create_user_message
    from grimoire.core.query import QueryParams, query
    from grimoire.core.tool import ToolUseContext

    grimoire_path = Path(app.cwd) / MEMORY_FILE_NAME

    if grimoire_path.exists() and not args.strip():
        chat.info(f"{MEMORY_FILE_NAME} already exists at {grimoire_path}")
        chat.info("The model will suggest improvements to the existing file.")

    chat.info("Analyzing project to generate GRIMOIRE.md...")

    context = ToolUseContext(
        cwd=app.cwd,
        session_id=app.session_id,
        permission_mode=app.permission_mode,
        permission_callback=app._permission_callback,
    )
    system = list(app.system_prompt) if isinstance(app.system_prompt, list) else [app.system_prompt]

    params = QueryParams(
        messages=[create_user_message(INIT_PROMPT)],
        system_prompt=system,
        tools=app.tools,
        provider=app.provider,
        context=context,
    )

    text_parts: list[str] = []
    try:
        async for event in query(params):
            if event.stream_event and event.stream_event.type == "text_delta":
                text = event.stream_event.text or ""
                text_parts.append(text)
            elif event.tool_result:
                tool_name = event.tool_name or "unknown"
                chat.add_tool_result(
                    tool_name,
                    event.tool_input,
                    event.tool_result.content,
                    event.tool_result.is_error,
                )
    except Exception as e:
        chat.error(f"Init failed: {e}")
        return

    chat.flush_reads()
    result_text = "".join(text_parts).strip()
    if result_text:
        chat.assistant_text(result_text)

    # Check if the model wrote the file
    if grimoire_path.exists():
        content = grimoire_path.read_text()
        chat.write(chat._text(f"  [rgb(78,186,101)]Created {MEMORY_FILE_NAME}[/]", markup=True))
        chat.info(f"  {len(content)} chars written to {grimoire_path}")
    else:
        chat.info(f"{MEMORY_FILE_NAME} was not created. The model may need write permissions.")
