"""The /resume command — restore a previous session."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def _load_and_replay(session_id: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Load a session and replay its messages into the chat display."""
    from grimoire.core.message import AssistantMessage, TextBlock, UserMessage
    from grimoire.utils.session import load_session

    messages = load_session(app.session_dir, session_id)
    app.messages = messages
    app.session_id = session_id
    app._saved_msg_count = len(messages)

    chat.clear()
    chat.info(f"Resumed session ({len(messages)} messages)")
    chat.write(chat._text(""))

    for msg in messages:
        if isinstance(msg, UserMessage):
            if isinstance(msg.content, str):
                chat.user_message(msg.content)
            elif msg.content:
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


async def handle_resume(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """List and restore a previous session."""
    from grimoire.utils.session import list_sessions

    sessions = list_sessions(app.session_dir)

    if not sessions:
        chat.info("No saved sessions found.")
        return

    if args.strip():
        # Resume by ID prefix
        target = args.strip()
        match = None
        for s in sessions:
            if s.session_id.startswith(target):
                match = s
                break
        if not match:
            chat.error(f"No session found matching: {target}")
            return
        await _load_and_replay(match.session_id, chat, app)
        return

    # No args — show interactive picker
    selected_id = await app.show_session_picker(sessions[:10])
    if not selected_id:
        chat.info("No session selected.")
        return
    await _load_and_replay(selected_id, chat, app)
