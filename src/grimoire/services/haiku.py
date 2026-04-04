"""Lightweight Haiku query helper for WebFetch summarization."""

from __future__ import annotations

HAIKU_MODEL = "claude-haiku-4-5-20251001"


async def query_haiku(system: str, user_content: str, max_tokens: int = 4096) -> str:
    """Send a one-shot query to Haiku and return the text response."""
    import anthropic

    from grimoire.services.oauth import load_tokens

    # Try OAuth first, fall back to API key
    tokens = load_tokens()
    if tokens and not tokens.is_expired():
        client = anthropic.AsyncAnthropic(
            api_key=tokens.access_token,
            default_headers={"anthropic-beta": "oauth-2025-04-20"},
        )
    else:
        client = anthropic.AsyncAnthropic()

    response = await client.messages.create(
        model=HAIKU_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_content}],
    )

    return response.content[0].text if response.content else ""
