"""The /review command — code review of current changes or a PR."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

REVIEW_PROMPT = """\
Review the following code changes. Provide a structured review:

1. **Summary**: What do these changes do? (1-2 sentences)
2. **Issues**: Any bugs, security concerns, or logic errors
3. **Suggestions**: Improvements for readability, performance, or maintainability
4. **Verdict**: LGTM / Needs changes / Needs discussion

Be concise and actionable. Focus on what matters.

{diff_context}
"""


async def handle_review(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Review code changes — current diff or a PR number."""
    from grimoire.core.message import create_user_message
    from grimoire.core.query import QueryParams, query
    from grimoire.core.tool import ToolUseContext

    pr_number = args.strip()

    if pr_number:
        # Review a specific PR
        try:
            result = subprocess.run(
                ["gh", "pr", "diff", pr_number],
                capture_output=True,
                text=True,
                cwd=app.cwd,
                timeout=30,
            )
            if result.returncode != 0:
                chat.error(f"Failed to fetch PR #{pr_number}: {result.stderr.strip()}")
                return
            diff_text = result.stdout
            diff_context = f"PR #{pr_number} diff:\n```\n{diff_text[:12000]}\n```"
        except FileNotFoundError:
            chat.error("gh CLI not found. Install it: https://cli.github.com")
            return
    else:
        # Review uncommitted changes
        try:
            result = subprocess.run(
                ["git", "diff"],
                capture_output=True,
                text=True,
                cwd=app.cwd,
                timeout=10,
            )
            if not result.stdout.strip():
                # Try staged changes
                result = subprocess.run(
                    ["git", "diff", "--cached"],
                    capture_output=True,
                    text=True,
                    cwd=app.cwd,
                    timeout=10,
                )
            if not result.stdout.strip():
                chat.info("No changes to review. Provide a PR number: /review 123")
                return
            diff_text = result.stdout
            diff_context = f"Uncommitted changes:\n```\n{diff_text[:12000]}\n```"
        except (subprocess.TimeoutExpired, FileNotFoundError):
            chat.error("git not available.")
            return

    if len(diff_text) > 12000:
        chat.info(f"Diff truncated from {len(diff_text)} to 12000 chars for review.")

    chat.info("Reviewing changes...")

    prompt = REVIEW_PROMPT.format(diff_context=diff_context)

    context = ToolUseContext(cwd=app.cwd, session_id=app.session_id)
    system = list(app.system_prompt) if isinstance(app.system_prompt, list) else [app.system_prompt]
    system.append("You are a senior code reviewer. Be thorough but concise.")
    params = QueryParams(
        messages=[create_user_message(prompt)],
        system_prompt=system,
        tools=app.tools,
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
        chat.error(f"Review failed: {e}")
        return

    review = "".join(text_parts).strip()
    if review:
        chat.assistant_text(review)
