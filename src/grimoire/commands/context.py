"""The /context command — show context window token usage."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

CHARS_PER_TOKEN = 4


async def handle_context(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show estimated context window usage."""
    from grimoire.core.message import (
        AssistantMessage,
        TextBlock,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
    )

    user_chars = 0
    assistant_chars = 0
    tool_chars = 0
    if isinstance(app.system_prompt, list):
        system_chars = sum(len(s) for s in app.system_prompt)
    elif app.system_prompt:
        system_chars = len(app.system_prompt)
    else:
        system_chars = 0
    msg_count = len(app.messages)

    for msg in app.messages:
        if isinstance(msg, UserMessage):
            if isinstance(msg.content, str):
                user_chars += len(msg.content)
            else:
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        user_chars += len(block.text)
                    elif isinstance(block, ToolResultBlock):
                        tool_chars += len(block.content)
        elif isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    assistant_chars += len(block.text)
                elif isinstance(block, ToolUseBlock):
                    tool_chars += len(str(block.input))

    total_chars = system_chars + user_chars + assistant_chars + tool_chars
    total_tokens = total_chars // CHARS_PER_TOKEN
    system_tokens = system_chars // CHARS_PER_TOKEN
    user_tokens = user_chars // CHARS_PER_TOKEN
    assistant_tokens = assistant_chars // CHARS_PER_TOKEN
    tool_tokens = tool_chars // CHARS_PER_TOKEN

    # Context window size
    context_window = 200_000
    if "opus" in app.provider.model:
        context_window = 200_000
    usage_pct = (total_tokens / context_window) * 100

    # Build a visual bar
    bar_width = 30
    filled = int((usage_pct / 100) * bar_width)
    bar = "█" * filled + "░" * (bar_width - filled)

    color = (
        "rgb(78,186,101)" if usage_pct < 60 else "yellow" if usage_pct < 85 else "rgb(255,107,128)"
    )

    chat.write(chat._text(""))
    chat.write(chat._text("[bold]Context Usage[/bold]", markup=True))
    chat.write(chat._text(f"  [{color}]{bar}[/] {usage_pct:.1f}%", markup=True))
    chat.write(
        chat._text(f"  ~{total_tokens:,} / {context_window:,} tokens estimated", markup=True)
    )
    chat.write(chat._text(""))
    chat.write(chat._text(f"  Messages:  {msg_count}"))
    chat.write(chat._text(f"  System:    ~{system_tokens:,} tokens"))
    chat.write(chat._text(f"  User:      ~{user_tokens:,} tokens"))
    chat.write(chat._text(f"  Assistant: ~{assistant_tokens:,} tokens"))
    chat.write(chat._text(f"  Tools:     ~{tool_tokens:,} tokens"))
