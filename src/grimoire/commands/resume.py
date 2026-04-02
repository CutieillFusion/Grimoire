"""The /resume command — restore a previous session."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_resume(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """List and restore a previous session."""
    from grimoire.utils.session import list_sessions, load_session

    sessions = list_sessions(app.session_dir)

    if not sessions:
        chat.info("No saved sessions found.")
        return

    if args.strip():
        # Resume a specific session by ID (or partial match)
        target = args.strip()
        match = None
        for s in sessions:
            if s.session_id.startswith(target):
                match = s
                break
        if not match:
            chat.error(f"No session found matching: {target}")
            return
        messages = load_session(app.session_dir, match.session_id)
        app.messages = messages
        app.session_id = match.session_id
        app._saved_msg_count = len(messages)

        # Replay messages into the chat display
        from grimoire.core.message import AssistantMessage, TextBlock, UserMessage

        chat.clear()
        chat.info(f"Resumed session ({len(messages)} messages)")
        chat.write(chat._text(""))

        for msg in messages:
            if isinstance(msg, UserMessage):
                if isinstance(msg.content, str):
                    chat.user_message(msg.content)
                elif msg.content:
                    # Check if it's a tool result or plain text
                    for block in msg.content:
                        if isinstance(block, TextBlock):
                            chat.user_message(block.text)
            elif isinstance(msg, AssistantMessage):
                text_parts = []
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        text_parts.append(block.text)
                if text_parts:
                    chat.assistant_text("".join(text_parts))
        return

    # List recent sessions
    chat.write(chat._text(""))
    chat.write(chat._text("[bold]Recent sessions:[/bold]", markup=True))
    for s in sessions[:10]:
        age = time.time() - s.modified
        if age < 3600:
            age_str = f"{int(age / 60)}m ago"
        elif age < 86400:
            age_str = f"{int(age / 3600)}h ago"
        else:
            age_str = f"{int(age / 86400)}d ago"

        sid_short = s.session_id[:8]
        preview = s.first_message[:50]
        chat.write(
            chat._text(
                f"  [bold]{sid_short}[/]  [dim]{age_str:>6s}[/]  {s.message_count:>3d} msgs  {preview}",
                markup=True,
            )
        )
    chat.write(chat._text(""))
    chat.info("  Usage: /resume <session-id-prefix>")
