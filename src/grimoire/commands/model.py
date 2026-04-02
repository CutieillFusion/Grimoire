"""The /model command — switch the active model mid-session."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp

KNOWN_MODELS = [
    "claude-sonnet-4-6",
    "claude-opus-4-6",
    "claude-haiku-4-5-20251001",
]


async def handle_model(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Switch the active model."""
    model_name = args.strip()

    if not model_name:
        chat.info(f"Current model: {app.provider.model}")
        chat.info(f"Available: {', '.join(KNOWN_MODELS)}")
        chat.info("Usage: /model <model-name>")
        return

    old_model = app.provider.model
    app.provider.config.model = model_name

    # Update the status bar
    from grimoire.ui.app import RESPONSE_GUTTER

    status_bar = app.query_one("#status-bar")
    status_bar.update(f" {model_name}  {RESPONSE_GUTTER}  {app.cwd}")

    chat.info(f"Model changed: {old_model} → {model_name}")
