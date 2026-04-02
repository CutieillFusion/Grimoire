"""Command registry for Grimoire slash commands."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

# Handler signature: async (args: str, chat: ChatDisplay, app: GrimoireApp) -> None
CommandHandler = Callable[..., Coroutine[Any, Any, None]]


@dataclass
class Command:
    """A registered slash command."""

    name: str
    description: str
    handler: CommandHandler


class CommandRegistry:
    """Registry of all available slash commands."""

    def __init__(self) -> None:
        self._commands: dict[str, Command] = {}

    def register(self, name: str, description: str, handler: CommandHandler) -> None:
        self._commands[name] = Command(name=name, description=description, handler=handler)

    def get(self, name: str) -> Command | None:
        return self._commands.get(name)

    def all(self) -> list[Command]:
        return sorted(self._commands.values(), key=lambda c: c.name)

    def __contains__(self, name: str) -> bool:
        return name in self._commands
