"""The /diff command — show uncommitted git changes."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


async def handle_diff(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show uncommitted git changes."""
    try:
        # Get git status
        status = subprocess.run(
            ["git", "status", "--short"],
            capture_output=True,
            text=True,
            cwd=app.cwd,
            timeout=10,
        )

        if status.returncode != 0:
            chat.error("Not a git repository or git not available.")
            return

        status_text = status.stdout.strip()
        if not status_text:
            chat.info("No uncommitted changes.")
            return

        chat.write(chat._text(""))
        chat.write(chat._text("[bold]Git Status:[/bold]", markup=True))
        for line in status_text.split("\n"):
            # Color based on status
            if line.startswith("M") or line.startswith(" M"):
                chat.write(chat._text(f"  [yellow]{line}[/yellow]", markup=True))
            elif line.startswith("A") or line.startswith("??"):
                chat.write(chat._text(f"  [green]{line}[/green]", markup=True))
            elif line.startswith("D"):
                chat.write(chat._text(f"  [red]{line}[/red]", markup=True))
            else:
                chat.write(chat._text(f"  {line}"))

        # Get diff
        diff = subprocess.run(
            ["git", "diff", "--stat"],
            capture_output=True,
            text=True,
            cwd=app.cwd,
            timeout=10,
        )

        if diff.stdout.strip():
            chat.write(chat._text(""))
            chat.write(chat._text("[bold]Diff Summary:[/bold]", markup=True))
            for line in diff.stdout.strip().split("\n"):
                chat.write(chat._text(f"  [dim]{line}[/dim]", markup=True))

    except subprocess.TimeoutExpired:
        chat.error("Git command timed out.")
    except FileNotFoundError:
        chat.error("git not found. Is it installed?")
