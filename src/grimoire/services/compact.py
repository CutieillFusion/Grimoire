"""Compaction service — summarize conversations to free context window."""

from __future__ import annotations

from grimoire.constants.limits import (
    AUTOCOMPACT_BUFFER_TOKENS,
    CHARS_PER_TOKEN,
    COMPACT_SUMMARY_RESERVED_TOKENS,
    DEFAULT_CONTEXT_WINDOW,
)
from grimoire.core.message import (
    AssistantMessage,
    Message,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)


def estimate_tokens(messages: list[Message]) -> int:
    """Rough token estimate from message content."""
    total_chars = 0
    for msg in messages:
        if isinstance(msg, UserMessage):
            if isinstance(msg.content, str):
                total_chars += len(msg.content)
            else:
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        total_chars += len(block.text)
                    elif isinstance(block, ToolResultBlock):
                        total_chars += len(block.content)
        elif isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    total_chars += len(block.text)
                elif isinstance(block, ToolUseBlock):
                    total_chars += len(str(block.input))
    return total_chars // CHARS_PER_TOKEN


def should_auto_compact(
    messages: list[Message],
    context_window: int = DEFAULT_CONTEXT_WINDOW,
) -> bool:
    """Check if auto-compaction should trigger."""
    threshold = context_window - COMPACT_SUMMARY_RESERVED_TOKENS - AUTOCOMPACT_BUFFER_TOKENS
    return estimate_tokens(messages) > threshold
