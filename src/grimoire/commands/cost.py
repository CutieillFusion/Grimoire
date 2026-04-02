"""The /cost command — show session cost and token usage."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_cost(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show session cost breakdown."""
    from grimoire.services.cost_tracker import get_cost_tracker

    tracker = get_cost_tracker()

    if not tracker.model_usage:
        chat.info("No API usage recorded yet.")
        return

    chat.write(chat._text(""))
    chat.write(chat._text("[bold]Session Cost[/bold]", markup=True))
    for line in tracker.format_summary().split("\n"):
        chat.write(chat._text(f"  {line}"))
