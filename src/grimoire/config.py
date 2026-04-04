"""Config system — persistent settings with hierarchy."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from grimoire.constants.identity import (
    CONFIG_DIR_NAME,
    LOCAL_SETTINGS_FILE,
    SETTINGS_FILE,
)
from grimoire.constants.limits import DEFAULT_MODEL


class LspServerConfig(BaseModel):
    """Configuration for a single LSP server."""

    command: str | list[str] = ""
    enabled: bool = True


class GrimoireSettings(BaseModel):
    """Grimoire configuration settings."""

    model: str = DEFAULT_MODEL
    permission_mode: str = "default"  # default, "accept edits", plan, pair, auto
    auto_compact: bool = True
    theme: str = "dark"
    max_output_tokens: int = 16_384
    lsp_enabled: bool = True
    lsp_diagnostics_timeout: float = 5.0
    lsp: dict[str, LspServerConfig] = {}


def load_settings(cwd: str | None = None) -> GrimoireSettings:
    """Load settings from the config hierarchy.

    Priority (later overrides earlier):
    1. ~/.grimoire/settings.json (user)
    2. <project>/.grimoire/settings.json (shared)
    3. <project>/.grimoire/settings.local.json (gitignored)
    """
    merged: dict[str, Any] = {}

    # User settings
    user_settings = Path.home() / CONFIG_DIR_NAME / SETTINGS_FILE
    if user_settings.exists():
        with contextlib.suppress(json.JSONDecodeError, OSError):
            merged.update(json.loads(user_settings.read_text()))

    # Project settings
    if cwd:
        project_settings = Path(cwd) / CONFIG_DIR_NAME / SETTINGS_FILE
        if project_settings.exists():
            with contextlib.suppress(json.JSONDecodeError, OSError):
                merged.update(json.loads(project_settings.read_text()))

        # Local settings (gitignored)
        local_settings = Path(cwd) / CONFIG_DIR_NAME / LOCAL_SETTINGS_FILE
        if local_settings.exists():
            with contextlib.suppress(json.JSONDecodeError, OSError):
                merged.update(json.loads(local_settings.read_text()))

    return GrimoireSettings.model_validate(merged)


def save_user_settings(settings: GrimoireSettings) -> None:
    """Save settings to the user config file."""
    path = Path.home() / CONFIG_DIR_NAME / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(settings.model_dump_json(indent=2) + "\n")
