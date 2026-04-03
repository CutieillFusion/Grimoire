"""The /model command — switch the active model mid-session."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_model(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Switch the active model."""
    from grimoire.constants.models import display_name, known_models, resolve_model

    model_name = args.strip()

    if not model_name:
        chat.info(f"Current model: {display_name(app.provider.model)} ({app.provider.model})")
        chat.info("Available models:")
        for m in known_models():
            aliases = ", ".join(m.aliases)
            current = " ← current" if m.api_id == app.provider.model else ""
            chat.info(f"  {m.display_name} ({aliases}){current}")
        chat.info("Usage: /model <name or alias>")
        return

    resolved = resolve_model(model_name)
    old_display = display_name(app.provider.model)
    app.provider.config.model = resolved
    new_display = display_name(resolved)

    app._update_status_bar()
    chat.info(f"Model changed: {old_display} → {new_display}")
