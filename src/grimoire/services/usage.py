"""Fetch account-level rate limit utilization from the Claude AI API."""

from __future__ import annotations

from dataclasses import dataclass

import httpx


USAGE_URL = "https://api.anthropic.com/api/oauth/usage"


@dataclass
class RateLimit:
    utilization: float | None = None  # percentage 0-100
    resets_at: str | None = None  # ISO 8601 timestamp


@dataclass
class ExtraUsage:
    is_enabled: bool = False
    monthly_limit: float | None = None
    used_credits: float | None = None
    utilization: float | None = None  # percentage 0-100


@dataclass
class Utilization:
    five_hour: RateLimit | None = None
    seven_day: RateLimit | None = None
    seven_day_opus: RateLimit | None = None
    seven_day_sonnet: RateLimit | None = None
    extra_usage: ExtraUsage | None = None


def _parse_rate_limit(data: dict | None) -> RateLimit | None:
    if not data:
        return None
    return RateLimit(
        utilization=data.get("utilization"),
        resets_at=data.get("resets_at"),
    )


def _parse_extra_usage(data: dict | None) -> ExtraUsage | None:
    if not data:
        return None
    return ExtraUsage(
        is_enabled=data.get("is_enabled", False),
        monthly_limit=data.get("monthly_limit"),
        used_credits=data.get("used_credits"),
        utilization=data.get("utilization"),
    )


async def fetch_utilization() -> Utilization | None:
    """Fetch rate limit utilization from the Claude AI API.

    Returns None if not authenticated via OAuth or on any error.
    """
    from grimoire.services.oauth import load_tokens

    tokens = load_tokens()
    if not tokens or tokens.is_expired():
        return None

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                USAGE_URL,
                headers={
                    "Authorization": f"Bearer {tokens.access_token}",
                    "anthropic-beta": "oauth-2025-04-20",
                },
                timeout=5.0,
            )

        if response.status_code != 200:
            return None

        data = response.json()
        return Utilization(
            five_hour=_parse_rate_limit(data.get("five_hour")),
            seven_day=_parse_rate_limit(data.get("seven_day")),
            seven_day_opus=_parse_rate_limit(data.get("seven_day_opus")),
            seven_day_sonnet=_parse_rate_limit(data.get("seven_day_sonnet")),
            extra_usage=_parse_extra_usage(data.get("extra_usage")),
        )
    except Exception:
        return None
