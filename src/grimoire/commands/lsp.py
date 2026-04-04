"""The /lsp command — show LSP server status."""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_lsp(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show LSP language server status."""
    from grimoire.services.lsp_manager import (
        EXTENSION_TO_LANGUAGE,
        LSP_SERVER_DEFAULTS,
        LspManager,
    )

    chat.write(chat._text(""))
    chat.write(chat._text("[bold]LSP Language Servers[/bold]", markup=True))

    # Show active servers if manager is running
    manager: LspManager | None = getattr(app, "lsp_manager", None)
    if manager and manager.active_servers:
        chat.write(chat._text(""))
        chat.write(chat._text("  [rgb(78,186,101)]Active:[/]", markup=True))
        for name in manager.active_servers:
            client = manager._clients.get(name)
            cmd = " ".join(client.command) if client else "unknown"
            chat.write(chat._text(f"    [rgb(78,186,101)]●[/] {name} [dim]({cmd})[/dim]", markup=True))
    elif manager:
        chat.write(chat._text(""))
        chat.write(chat._text("  [dim]No servers currently active[/dim]", markup=True))
    else:
        chat.write(chat._text(""))
        chat.write(chat._text("  [dim]LSP disabled[/dim]", markup=True))

    # Show detected languages for this project
    if manager:
        detected = manager._detect_languages()
        if detected:
            chat.write(chat._text(""))
            chat.write(chat._text("  [bold]Detected languages:[/bold] " + ", ".join(detected), markup=True))

    # Show all known servers and whether they're installed
    chat.write(chat._text(""))
    chat.write(chat._text("  [bold]Available servers:[/bold]", markup=True))
    for lang in sorted(LSP_SERVER_DEFAULTS):
        cfg = LSP_SERVER_DEFAULTS[lang]
        cmd = cfg["command"]
        binary = cmd[0]
        installed = shutil.which(binary) is not None

        # Check alternates too
        alt_found = None
        if not installed:
            for alt in cfg.get("alt_commands", []):
                if shutil.which(alt[0]):
                    alt_found = alt[0]
                    break

        if installed:
            status = "[rgb(78,186,101)]installed[/]"
        elif alt_found:
            status = f"[rgb(78,186,101)]installed[/] [dim](via {alt_found})[/dim]"
        else:
            status = "[rgb(255,107,128)]not found[/]"

        exts = ", ".join(cfg["extensions"])
        chat.write(
            chat._text(
                f"    {lang:<12} {' '.join(cmd):<40} {status} [dim]({exts})[/dim]",
                markup=True,
            )
        )
