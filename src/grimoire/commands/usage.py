"""The /usage command — show account rate limit utilization."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


def _format_reset_time(resets_at: str) -> str:
    """Convert an ISO 8601 timestamp to a relative 'resets in ...' string."""
    try:
        reset_dt = datetime.fromisoformat(resets_at)
        if reset_dt.tzinfo is None:
            reset_dt = reset_dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        delta = reset_dt - now

        total_seconds = int(delta.total_seconds())
        if total_seconds <= 0:
            return "resets soon"

        days = total_seconds // 86400
        hours = (total_seconds % 86400) // 3600
        minutes = (total_seconds % 3600) // 60

        parts = []
        if days:
            parts.append(f"{days}d")
        if hours:
            parts.append(f"{hours}h")
        if minutes and not days:
            parts.append(f"{minutes}m")

        return f"Resets in {' '.join(parts)}" if parts else "resets soon"
    except Exception:
        return ""


def _bar_color(pct: float) -> str:
    if pct < 60:
        return "rgb(78,186,101)"
    if pct < 85:
        return "yellow"
    return "rgb(255,107,128)"


def _render_limit(chat: ChatDisplay, label: str, utilization: float | None, resets_at: str | None) -> None:
    """Render a single rate limit section with progress bar."""
    if utilization is None:
        return

    bar_width = 30
    filled = int((utilization / 100) * bar_width)
    bar = "\u2588" * filled + "\u2591" * (bar_width - filled)
    color = _bar_color(utilization)

    chat.write(chat._text(f"  {label}"))
    chat.write(chat._text(f"  [{color}]{bar}[/] {utilization:.1f}%", markup=True))

    if resets_at:
        reset_str = _format_reset_time(resets_at)
        if reset_str:
            chat.write(chat._text(f"  {reset_str}"))

    chat.write(chat._text(""))


async def handle_usage(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show account rate limit utilization."""
    from grimoire.services.usage import fetch_utilization

    chat.write(chat._text(""))
    chat.write(chat._text("  Fetching usage data..."))

    utilization = await fetch_utilization()

    if utilization is None:
        chat.info("Could not fetch usage data. You may need to log in with `grim --login`.")
        return

    has_any = any((
        utilization.five_hour,
        utilization.seven_day,
        utilization.seven_day_opus,
        utilization.seven_day_sonnet,
        utilization.extra_usage and utilization.extra_usage.is_enabled,
    ))

    if not has_any:
        chat.info("No usage limits found for your account.")
        return

    chat.write(chat._text(""))
    chat.write(chat._text("[bold]Plan Usage[/bold]", markup=True))
    chat.write(chat._text(""))

    if utilization.five_hour:
        _render_limit(chat, "5-hour limit", utilization.five_hour.utilization, utilization.five_hour.resets_at)

    if utilization.seven_day:
        _render_limit(chat, "7-day limit", utilization.seven_day.utilization, utilization.seven_day.resets_at)

    if utilization.seven_day_opus:
        _render_limit(chat, "7-day Opus limit", utilization.seven_day_opus.utilization, utilization.seven_day_opus.resets_at)

    if utilization.seven_day_sonnet:
        _render_limit(chat, "7-day Sonnet limit", utilization.seven_day_sonnet.utilization, utilization.seven_day_sonnet.resets_at)

    if utilization.extra_usage and utilization.extra_usage.is_enabled:
        eu = utilization.extra_usage
        _render_limit(chat, "Extra Usage", eu.utilization, resets_at=None)
        if eu.used_credits is not None and eu.monthly_limit is not None:
            chat.write(chat._text(f"  ${eu.used_credits:.2f} / ${eu.monthly_limit:.2f}"))
