"""The /compact command — summarize conversation to free context window."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

COMPACT_PROMPT = """\
Summarize this conversation so far. Produce a structured summary with these sections:

1. **Primary Request**: What the user originally asked for
2. **Key Decisions**: Important choices or directions taken
3. **Files Modified**: List any files that were read, created, or edited
4. **Current State**: Where things stand right now
5. **Next Steps**: What remains to be done, if anything

Be concise but preserve all critical context needed to continue the work.
"""


async def handle_compact(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Summarize conversation and replace history with summary."""
    from grimoire.core.message import create_user_message
    from grimoire.core.query import QueryParams, query
    from grimoire.core.tool import ToolUseContext

    if len(app.messages) < 2:
        chat.info("Nothing to compact — conversation is too short.")
        return

    msg_count = len(app.messages)
    chat.info(f"Compacting {msg_count} messages...")

    # Run a summarization query
    context = ToolUseContext(cwd=app.cwd, session_id=app.session_id)
    summary_messages = list(app.messages) + [create_user_message(COMPACT_PROMPT)]
    system = list(app.system_prompt) if isinstance(app.system_prompt, list) else [app.system_prompt]
    system.append("You are a conversation summarizer. Produce a concise structured summary.")

    params = QueryParams(
        messages=summary_messages,
        system_prompt=system,
        tools=app.tools,
        provider=app.provider,
        context=context,
        max_turns=1,
    )

    summary_parts: list[str] = []
    try:
        async for event in query(params):
            if event.stream_event and event.stream_event.type == "text_delta":
                summary_parts.append(event.stream_event.text or "")
    except Exception as e:
        chat.error(f"Compact failed: {e}")
        return

    summary = "".join(summary_parts)
    if not summary.strip():
        chat.error("Compact produced an empty summary.")
        return

    # Replace conversation with the summary
    app.messages = [
        create_user_message(f"[Conversation compacted from {msg_count} messages]\n\n{summary}"),
    ]

    chat.info(f"Compacted {msg_count} messages → 1 summary message.")
