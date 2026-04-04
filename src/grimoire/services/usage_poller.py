"""Background poller for API usage utilization.

Polls the Claude AI usage endpoint every 30 minutes and reports
the 5-hour utilization as a fill ratio (0-1) for the gradient border.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

POLL_INTERVAL_S = 30 * 60  # 30 minutes, matching Claude Code


class UsagePoller:
    """Polls API usage and invokes a callback when the fill ratio changes."""

    def __init__(self, on_change: Callable[[float], Any]) -> None:
        self._on_change = on_change
        self._fill_ratio: float = 0.0
        self._task: asyncio.Task | None = None

    @property
    def fill_ratio(self) -> float:
        return self._fill_ratio

    def start(self) -> None:
        """Start the background polling loop."""
        if self._task is None or self._task.done():
            self._task = asyncio.ensure_future(self._poll_loop())

    def stop(self) -> None:
        """Cancel the background polling loop."""
        if self._task and not self._task.done():
            self._task.cancel()

    async def _poll_loop(self) -> None:
        """Poll on startup, then every POLL_INTERVAL_S seconds."""
        while True:
            await self._poll_once()
            await asyncio.sleep(POLL_INTERVAL_S)

    async def _poll_once(self) -> None:
        """Fetch utilization and update fill ratio if changed."""
        try:
            from grimoire.services.usage import fetch_utilization

            utilization = await fetch_utilization()
            if utilization and utilization.five_hour and utilization.five_hour.utilization is not None:
                new_ratio = utilization.five_hour.utilization / 100.0
            else:
                new_ratio = 0.0

            if abs(new_ratio - self._fill_ratio) > 0.001:
                self._fill_ratio = new_ratio
                self._on_change(new_ratio)
        except Exception:
            pass  # Don't crash on polling errors
