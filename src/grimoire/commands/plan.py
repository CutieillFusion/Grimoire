"""The /plan command — enter/exit plan mode, show/manage plans."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_plan(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Manage plan mode."""
    from grimoire.core.permission import PermissionMode
    from grimoire.utils.plans import get_plan, get_plan_file_path

    subcommand = args.strip().lower()

    if subcommand == "show":
        # Show current plan
        plan = get_plan(app.session_id)
        if plan:
            plan_path = get_plan_file_path(app.session_id)
            chat.write(chat._text(""))
            chat.write(chat._text(f"[bold]Plan[/bold] [dim]({plan_path})[/dim]", markup=True))
            chat.assistant_text(plan)
        else:
            chat.info("No plan file exists yet.")
        return

    if subcommand == "exit":
        # Exit plan mode and show plan for approval
        if app.permission_mode != PermissionMode.PLAN:
            chat.info("Not in plan mode.")
            return
        await _show_plan_approval(chat, app)
        return

    if subcommand == "":
        # Toggle plan mode
        if app.permission_mode == PermissionMode.PLAN:
            # Already in plan mode — show plan or exit
            plan = get_plan(app.session_id)
            if plan:
                await _show_plan_approval(chat, app)
            else:
                chat.info("In plan mode. No plan written yet.")
                chat.info(f"  Plan file: {get_plan_file_path(app.session_id)}")
        else:
            # Enter plan mode
            app._pre_plan_mode = app.permission_mode
            app.permission_mode = PermissionMode.PLAN
            app._update_status_bar()
            app._inject_mode_change_message(
                "Entered plan mode. Read-only except plan file. "
                "Write your plan, then call ExitPlanMode when ready."
            )
            plan_path = get_plan_file_path(app.session_id)
            chat.write(chat._text(""))
            chat.write(
                chat._text(
                    "[rgb(100,180,255)]Plan mode active.[/] Write operations disabled except plan file.",
                    markup=True,
                )
            )
            chat.info(f"  Plan file: {plan_path}")
            chat.info("  Use /plan exit to review and approve, or Shift+Tab to cycle modes.")
        return

    chat.error(f"Unknown subcommand: {subcommand}. Use /plan, /plan show, or /plan exit.")


async def _show_plan_approval(chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show the plan and prompt for approval."""
    import asyncio

    from rich.markdown import Markdown
    from rich.text import Text

    from grimoire.core.permission import PermissionMode
    from grimoire.ui.app import PermissionPrompt, PromptInput
    from grimoire.utils.plans import get_plan, get_plan_file_path

    plan = get_plan(app.session_id)
    plan_path = get_plan_file_path(app.session_id)

    if not plan:
        chat.info("No plan to approve — write a plan first.")
        return

    # Display the plan
    chat.write(Text(""))
    chat.write(Text.from_markup(f"[bold]Plan[/bold] [dim]({plan_path})[/dim]"))
    chat.write(Text(""))
    chat.write(Markdown(plan))
    chat.write(Text(""))

    # Show approval prompt
    input_widget = app.query_one("#input", PromptInput)
    perm_prompt = app.query_one("#perm-prompt", PermissionPrompt)

    input_widget.display = False
    perm_prompt.set_choices(
        [
            ("approve", "Approve — start implementing"),
            ("reject", "Reject — give feedback"),
            ("continue", "Continue editing plan"),
        ]
    )
    perm_prompt.display = True
    perm_prompt.focus()

    # Wait for selection
    app._permission_response = None
    app._permission_event = asyncio.Event()
    app._waiting_permission = True

    await app._permission_event.wait()
    app._waiting_permission = False

    perm_prompt.display = False
    input_widget.display = True
    input_widget.focus()

    response = app._permission_response

    if response == "approve":
        # Exit plan mode
        app.permission_mode = getattr(app, "_pre_plan_mode", PermissionMode.DEFAULT)
        app._update_status_bar()
        app._inject_mode_change_message(
            f"Exited plan mode. Now in {app.permission_mode.value} mode. "
            f"You can now make edits, run tools, and take actions."
        )
        chat.write(Text.from_markup("[rgb(78,186,101)]Plan approved.[/] You can now make edits."))
        chat.info(f"  Plan file: {plan_path}")
    elif response == "reject":
        chat.write(Text.from_markup("[rgb(255,107,128)]Plan rejected.[/] Still in plan mode."))
        chat.info("  Edit the plan file and try /plan exit again.")
    else:
        chat.info("Continuing in plan mode.")
