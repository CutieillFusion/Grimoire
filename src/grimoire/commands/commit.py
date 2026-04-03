"""The /commit command — git commit with LLM-generated message."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

COMMIT_PROMPT = """\
Based on the git diff and status below, write a concise git commit message.

Rules:
- First line: short summary under 72 characters (imperative mood: "Add", "Fix", "Update")
- If needed, add a blank line then a brief body explaining *why*
- Do NOT include the diff itself in the message
- Output ONLY the commit message text, nothing else

Git Status:
{status}

Git Diff:
{diff}
"""


async def handle_commit(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Create a git commit with an LLM-generated message."""
    from grimoire.constants.identity import ATTRIBUTION_LINE
    from grimoire.core.message import create_user_message
    from grimoire.core.query import QueryParams, query
    from grimoire.core.tool import ToolUseContext

    # Gather git info
    try:
        status = subprocess.run(
            ["git", "status", "--short"],
            capture_output=True,
            text=True,
            cwd=app.cwd,
            timeout=10,
        )
        diff = subprocess.run(
            ["git", "diff", "--cached"],
            capture_output=True,
            text=True,
            cwd=app.cwd,
            timeout=10,
        )

        if status.returncode != 0:
            chat.error("Not a git repository.")
            return

        # If nothing is staged, show status and suggest staging
        if not diff.stdout.strip():
            # Check if there are unstaged changes
            if status.stdout.strip():
                chat.info("No staged changes. Stage files first with `git add`.")
                chat.info(f"Modified files:\n{status.stdout.strip()}")
            else:
                chat.info("No changes to commit.")
            return

    except (subprocess.TimeoutExpired, FileNotFoundError):
        chat.error("git not available.")
        return

    chat.info("Generating commit message...")

    # Truncate diff if too long
    diff_text = diff.stdout[:8000]
    if len(diff.stdout) > 8000:
        diff_text += "\n... (diff truncated)"

    prompt = COMMIT_PROMPT.format(status=status.stdout, diff=diff_text)

    # Ask the LLM for a commit message
    context = ToolUseContext(cwd=app.cwd, session_id=app.session_id)
    system = list(app.system_prompt) if isinstance(app.system_prompt, list) else [app.system_prompt]
    system.append(
        "You are a git commit message generator. Output ONLY the commit message text, nothing else."
    )
    params = QueryParams(
        messages=[create_user_message(prompt)],
        system_prompt=system,
        tools=app.tools,
        provider=app.provider,
        context=context,
        max_turns=1,
    )

    msg_parts: list[str] = []
    try:
        async for event in query(params):
            if event.stream_event and event.stream_event.type == "text_delta":
                msg_parts.append(event.stream_event.text or "")
    except Exception as e:
        chat.error(f"Failed to generate commit message: {e}")
        return

    commit_msg = "".join(msg_parts).strip()
    if not commit_msg:
        chat.error("LLM returned an empty commit message.")
        return

    # Add attribution
    full_msg = f"{commit_msg}\n\n{ATTRIBUTION_LINE}"

    chat.info(f"Commit message:\n{commit_msg}")
    chat.info("\nCreating commit...")

    # Execute the commit
    result = subprocess.run(
        ["git", "commit", "-m", full_msg],
        capture_output=True,
        text=True,
        cwd=app.cwd,
        timeout=30,
    )

    if result.returncode == 0:
        chat.write(chat._text("  [rgb(78,186,101)]Committed successfully.[/]", markup=True))
        chat.info(result.stdout.strip())
    else:
        chat.error(f"Commit failed: {result.stderr.strip()}")
