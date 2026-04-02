"""Abstract LLM provider interface.

Designed for multi-provider support — start with Anthropic,
add OpenAI/local models later by implementing this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


@dataclass
class StreamEvent:
    """A streaming event from the LLM provider."""

    type: str  # "text_delta", "tool_use_start", "tool_use_delta", "message_stop", etc.
    text: str | None = None
    tool_use_id: str | None = None
    tool_name: str | None = None
    tool_input_json: str | None = None
    stop_reason: str | None = None
    usage: dict[str, int] | None = None


@dataclass
class ProviderConfig:
    """Configuration for an LLM provider."""

    api_key: str | None = None
    auth_token: str | None = None  # OAuth Bearer token (used instead of api_key)
    model: str = ""
    max_tokens: int = 16_384
    base_url: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(self, config: ProviderConfig):
        self.config = config

    @abstractmethod
    async def stream(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str | list[str],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncGenerator[StreamEvent]:
        """Stream a response from the LLM.

        Yields StreamEvent objects as the response arrives.
        The caller is responsible for accumulating content blocks.
        """
        ...

    @property
    def model(self) -> str:
        return self.config.model
