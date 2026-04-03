"""Anthropic Claude API provider."""

from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

import anthropic

from grimoire import __version__

from .base import LLMProvider, ProviderConfig, StreamEvent

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

# Betas required for OAuth + Claude Code identification
OAUTH_BETAS = [
    "oauth-2025-04-20",
    "claude-code-20250219",
    "prompt-caching-scope-2026-01-05",
    "interleaved-thinking-2025-05-14",
    "context-management-2025-06-27",
    "redact-thinking-2026-02-12",
]

# Only sent when model string contains [1m] suffix (explicit 1M context opt-in)
CONTEXT_1M_BETA = "context-1m-2025-08-07"

# Generate a stable device ID for this installation
_device_id: str | None = None


def _get_device_id() -> str:
    """Get or create a persistent device ID."""
    global _device_id
    if _device_id:
        return _device_id

    from pathlib import Path

    from grimoire.constants.identity import CONFIG_DIR_NAME

    config_dir = Path.home() / CONFIG_DIR_NAME
    config_dir.mkdir(parents=True, exist_ok=True)
    device_id_file = config_dir / ".device_id"

    if device_id_file.exists():
        _device_id = device_id_file.read_text().strip()
    else:
        _device_id = str(uuid.uuid4())
        device_id_file.write_text(_device_id)

    return _device_id


class AnthropicProvider(LLMProvider):
    """LLM provider using the Anthropic Messages API with streaming."""

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._is_oauth = bool(config.auth_token)
        self._session_id = str(uuid.uuid4())
        self._cached_metadata: dict[str, Any] | None = None

        client_kwargs: dict[str, Any] = {
            "max_retries": 2,
            "timeout": 600.0,
        }

        if config.auth_token:
            # OAuth: use auth_token (Authorization: Bearer header)
            client_kwargs["auth_token"] = config.auth_token
            client_kwargs["default_headers"] = {
                "anthropic-beta": ",".join(OAUTH_BETAS),
                "x-app": "cli",
                "User-Agent": f"claude-cli/{__version__} (prod, cli)",
                "X-Claude-Code-Session-Id": self._session_id,
            }
        elif config.api_key:
            # API key: use api_key (x-api-key header)
            client_kwargs["api_key"] = config.api_key

        if config.base_url:
            client_kwargs["base_url"] = config.base_url

        self.client = anthropic.AsyncAnthropic(**client_kwargs)

    def _build_metadata(self) -> dict[str, Any] | None:
        """Build the metadata object required for OAuth requests. Cached after first call."""
        if not self._is_oauth:
            return None

        if self._cached_metadata is not None:
            return self._cached_metadata

        from grimoire.services.oauth import load_tokens

        tokens = load_tokens()
        account_uuid = ""
        if tokens and tokens.account_email:
            import hashlib

            account_uuid = hashlib.sha256(tokens.account_email.encode()).hexdigest()[:16]

        self._cached_metadata = {
            "user_id": json.dumps(
                {
                    "device_id": _get_device_id(),
                    "account_uuid": account_uuid,
                    "session_id": self._session_id,
                }
            ),
        }
        return self._cached_metadata

    async def stream(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str | list[str],
        tools: list[dict[str, Any]] | None = None,
        max_retries: int = 3,
    ) -> AsyncGenerator[StreamEvent]:
        """Stream a response from Claude, with retry logic for transient errors."""
        import asyncio

        for attempt in range(max_retries + 1):
            try:
                async for event in self._stream_once(messages, system_prompt, tools):
                    yield event
                return  # Success
            except anthropic.RateLimitError:
                if attempt < max_retries:
                    wait = min(2 ** (attempt + 1), 30)
                    yield StreamEvent(
                        type="text_delta",
                        text=f"\n[Rate limited, retrying in {wait}s...]\n",
                    )
                    await asyncio.sleep(wait)
                else:
                    raise
            except anthropic.APIConnectionError:
                if attempt < max_retries:
                    yield StreamEvent(
                        type="text_delta",
                        text="\n[Connection error, retrying...]\n",
                    )
                    await asyncio.sleep(2)
                else:
                    raise
            except anthropic.InternalServerError:
                if attempt < max_retries:
                    wait = min(2 ** (attempt + 1), 30)
                    yield StreamEvent(
                        type="text_delta",
                        text=f"\n[Server error, retrying in {wait}s...]\n",
                    )
                    await asyncio.sleep(wait)
                else:
                    raise

    async def _stream_once(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str | list[str],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncGenerator[StreamEvent]:
        """Single streaming attempt."""
        system = system_prompt if isinstance(system_prompt, str) else "\n\n".join(system_prompt)

        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "system": system,
            "messages": messages,
        }

        if tools:
            kwargs["tools"] = tools

        # Add metadata for OAuth requests (required for billing/routing)
        metadata = self._build_metadata()
        if metadata:
            kwargs["metadata"] = metadata

        # Add betas for OAuth requests
        if self._is_oauth:
            betas = list(OAUTH_BETAS)
            # Only enable 1M context when model string contains [1m] suffix
            if "[1m]" in self.config.model.lower():
                betas.append(CONTEXT_1M_BETA)
            kwargs["betas"] = betas

        async with self.client.beta.messages.stream(**kwargs) as stream:
            current_tool_id: str | None = None
            current_tool_name: str | None = None
            input_json_parts: list[str] = []

            async for event in stream:
                match event.type:
                    case "content_block_start":
                        block = event.content_block
                        if block.type == "tool_use":
                            current_tool_id = block.id
                            current_tool_name = block.name
                            input_json_parts = []
                            yield StreamEvent(
                                type="tool_use_start",
                                tool_use_id=block.id,
                                tool_name=block.name,
                            )
                        elif block.type == "text":
                            if block.text:
                                yield StreamEvent(type="text_delta", text=block.text)

                    case "content_block_delta":
                        delta = event.delta
                        if delta.type == "text_delta":
                            yield StreamEvent(type="text_delta", text=delta.text)
                        elif delta.type == "input_json_delta":
                            input_json_parts.append(delta.partial_json)
                            yield StreamEvent(
                                type="tool_use_delta",
                                tool_use_id=current_tool_id,
                                tool_input_json=delta.partial_json,
                            )

                    case "content_block_stop":
                        if current_tool_id is not None:
                            full_json = "".join(input_json_parts)
                            yield StreamEvent(
                                type="tool_use_complete",
                                tool_use_id=current_tool_id,
                                tool_name=current_tool_name,
                                tool_input_json=full_json if full_json else "{}",
                            )
                            current_tool_id = None
                            current_tool_name = None
                            input_json_parts = []

                    case "message_stop":
                        pass

                    case "message_delta":
                        usage_data = None
                        if hasattr(event, "usage") and event.usage:
                            usage_data = {
                                "output_tokens": event.usage.output_tokens,
                            }
                        yield StreamEvent(
                            type="message_delta",
                            stop_reason=event.delta.stop_reason if event.delta else None,
                            usage=usage_data,
                        )

            # Yield final usage from the accumulated message
            final_message = await stream.get_final_message()
            yield StreamEvent(
                type="message_complete",
                stop_reason=final_message.stop_reason,
                usage={
                    "input_tokens": final_message.usage.input_tokens,
                    "output_tokens": final_message.usage.output_tokens,
                    "cache_creation_input_tokens": getattr(
                        final_message.usage, "cache_creation_input_tokens", 0
                    ),
                    "cache_read_input_tokens": getattr(
                        final_message.usage, "cache_read_input_tokens", 0
                    ),
                },
            )


def create_anthropic_provider(
    api_key: str | None = None,
    auth_token: str | None = None,
    model: str | None = None,
) -> AnthropicProvider:
    """Create an Anthropic provider.

    Args:
        api_key: An Anthropic API key (sk-ant-...). Uses x-api-key header.
        auth_token: An OAuth Bearer token. Uses Authorization header.
        model: Model override.
    """
    import os

    from grimoire.constants.limits import DEFAULT_MAX_OUTPUT_TOKENS, DEFAULT_MODEL

    if not api_key and not auth_token:
        api_key = os.environ.get("GRIM_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")

    if not api_key and not auth_token:
        raise ValueError("No API key found. Run `grim --login` or set ANTHROPIC_API_KEY.")

    config = ProviderConfig(
        api_key=api_key,
        auth_token=auth_token,
        model=model or os.environ.get("GRIM_MODEL", DEFAULT_MODEL),
        max_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
    )
    return AnthropicProvider(config)
