"""Message types for the conversation history."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class TextBlock(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ToolUseBlock(BaseModel):
    type: Literal["tool_use"] = "tool_use"
    id: str
    name: str
    input: dict[str, Any]


class ToolResultBlock(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    tool_use_id: str
    content: str
    is_error: bool = False


ContentBlock = TextBlock | ToolUseBlock | ToolResultBlock


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


class UserMessage(BaseModel):
    type: Literal["user"] = "user"
    role: Literal["user"] = "user"
    content: str | list[ContentBlock]
    uuid: UUID = Field(default_factory=uuid4)
    parent_uuid: UUID | None = None


class AssistantMessage(BaseModel):
    type: Literal["assistant"] = "assistant"
    role: Literal["assistant"] = "assistant"
    content: list[ContentBlock] = Field(default_factory=list)
    uuid: UUID = Field(default_factory=uuid4)
    usage: Usage | None = None
    stop_reason: str | None = None


Message = UserMessage | AssistantMessage


def create_user_message(content: str | list[ContentBlock], **kwargs: Any) -> UserMessage:
    return UserMessage(content=content, **kwargs)


def create_tool_result_message(
    tool_use_id: str,
    content: str,
    is_error: bool = False,
) -> UserMessage:
    """Create a user message containing a tool result."""
    return UserMessage(
        content=[
            ToolResultBlock(
                tool_use_id=tool_use_id,
                content=content,
                is_error=is_error,
            )
        ]
    )


def extract_tool_uses(message: AssistantMessage) -> list[ToolUseBlock]:
    """Extract all tool_use blocks from an assistant message."""
    return [block for block in message.content if isinstance(block, ToolUseBlock)]


def extract_text(message: AssistantMessage) -> str:
    """Extract concatenated text from an assistant message."""
    parts = []
    for block in message.content:
        if isinstance(block, TextBlock):
            parts.append(block.text)
    return "".join(parts)


def messages_to_api_format(messages: list[Message]) -> list[dict[str, Any]]:
    """Convert messages to the Anthropic API format."""
    api_messages = []
    for msg in messages:
        if isinstance(msg, UserMessage):
            if isinstance(msg.content, str):
                api_messages.append({"role": "user", "content": msg.content})
            else:
                api_messages.append(
                    {
                        "role": "user",
                        "content": [block.model_dump() for block in msg.content],
                    }
                )
        elif isinstance(msg, AssistantMessage):
            api_messages.append(
                {
                    "role": "assistant",
                    "content": [block.model_dump() for block in msg.content],
                }
            )
    return api_messages
