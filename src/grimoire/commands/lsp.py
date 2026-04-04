"""The /lsp command — show LSP server status."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_lsp(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show LSP language server status."""
    from grimoire.services.lsp_manager import LSP_SERVER_DEFAULTS, LspManager

    chat.write(chat._text(""))
    chat.write(chat._text("[bold]LSP Language Servers[/bold]", markup=True))

    manager: LspManager | None = app.lsp_manager
    if manager and manager.active_servers:
        chat.write(chat._text(""))
        chat.write(chat._text("  [rgb(78,186,101)]Active:[/]", markup=True))
        for name in manager.active_servers:
            cmd_list = manager.get_client_command(name)
            cmd = " ".join(cmd_list) if cmd_list else "unknown"
            chat.write(chat._text(f"    [rgb(78,186,101)]●[/] {name} [dim]({cmd})[/dim]", markup=True))
    elif manager:
        chat.write(chat._text(""))
        chat.write(chat._text("  [dim]No servers currently active[/dim]", markup=True))
    else:
        chat.write(chat._text(""))
        chat.write(chat._text("  [dim]LSP disabled[/dim]", markup=True))

    if manager:
        detected = manager.detected_languages()
        if detected:
            chat.write(chat._text(""))
            chat.write(chat._text("  [bold]Detected languages:[/bold] " + ", ".join(detected), markup=True))

    chat.write(chat._text(""))
    chat.write(chat._text("  [bold]Available servers:[/bold]", markup=True))
    for lang in sorted(LSP_SERVER_DEFAULTS):
        cfg = LSP_SERVER_DEFAULTS[lang]
        cmd = cfg["command"]

        resolved, alt_name = LspManager.check_server_availability(lang)
        if resolved and not alt_name:
            status = "[rgb(78,186,101)]installed[/]"
        elif resolved and alt_name:
            status = f"[rgb(78,186,101)]installed[/] [dim](via {alt_name})[/dim]"
        else:
            status = "[rgb(255,107,128)]not found[/]"

        exts = ", ".join(cfg["extensions"])
        chat.write(
            chat._text(
                f"    {lang:<12} {' '.join(cmd):<40} {status} [dim]({exts})[/dim]",
                markup=True,
            )
        )
