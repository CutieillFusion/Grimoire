"""The /pair command — enter/exit pair mode (read-only investigation)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_pair(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Manage pair mode."""
    from grimoire.core.permission import PermissionMode

    subcommand = args.strip().lower()

    if subcommand == "exit":
        # Exit pair mode → transition to plan mode
        if app.permission_mode != PermissionMode.PAIR:
            chat.info("Not in pair mode.")
            return
        _exit_pair_to_plan(chat, app)
        return

    if subcommand == "":
        # Toggle pair mode
        if app.permission_mode == PermissionMode.PAIR:
            # Already in pair mode — exit to plan mode
            _exit_pair_to_plan(chat, app)
        else:
            # Enter pair mode
            app._pre_pair_mode = app.permission_mode
            app.permission_mode = PermissionMode.PAIR
            app._update_status_bar()
            app._inject_mode_change_message(
                "Entered pair mode. You are now a read-only investigator. "
                "Use read-only tools only. Ask questions with the AskUser tool."
            )
            chat.write(chat._text(""))
            chat.write(
                chat._text(
                    "[rgb(180,130,255)]Pair mode active.[/] Read-only investigation — write operations disabled.",
                    markup=True,
                )
            )
            chat.info("  Use /pair exit to transition to plan mode, or Shift+Tab to cycle modes.")
        return

    chat.error(f"Unknown subcommand: {subcommand}. Use /pair or /pair exit.")


def _exit_pair_to_plan(chat: ChatDisplay, app: GrimoireApp) -> None:
    """Exit pair mode and transition to plan mode."""
    from grimoire.core.permission import PermissionMode
    from grimoire.utils.plans import get_plan_file_path

    app.permission_mode = PermissionMode.PLAN
    app._pre_plan_mode = getattr(app, "_pre_pair_mode", PermissionMode.DEFAULT)
    app._update_status_bar()
    app._inject_mode_change_message(
        "Exited pair mode. Transitioned to plan mode. "
        "You can now write a plan to the plan file."
    )

    plan_path = get_plan_file_path(app.session_id)
    chat.write(chat._text(""))
    chat.write(
        chat._text(
            "[rgb(100,180,255)]Transitioned to plan mode.[/] Use your investigation findings to build a plan.",
            markup=True,
        )
    )
    chat.info(f"  Plan file: {plan_path}")
