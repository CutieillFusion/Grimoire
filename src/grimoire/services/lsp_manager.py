"""LSP manager — orchestrates multiple language server clients.

Auto-detects project languages, starts/stops servers, and provides
the high-level API that tools call for diagnostics.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any

from grimoire.services.lsp_client import LspClient
from grimoire.services.lsp_diagnostics import DiagnosticsStore

logger = logging.getLogger(__name__)

# Default LSP server configurations per language
LSP_SERVER_DEFAULTS: dict[str, dict[str, Any]] = {
    "python": {
        "command": ["pyright-langserver", "--stdio"],
        "alt_commands": [["pylsp"]],
        "language_id": "python",
        "extensions": [".py"],
    },
    "typescript": {
        "command": ["typescript-language-server", "--stdio"],
        "language_id": "typescript",
        "extensions": [".ts", ".tsx"],
    },
    "javascript": {
        "command": ["typescript-language-server", "--stdio"],
        "language_id": "javascript",
        "extensions": [".js", ".jsx"],
    },
    "rust": {
        "command": ["rust-analyzer"],
        "language_id": "rust",
        "extensions": [".rs"],
    },
    "go": {
        "command": ["gopls"],
        "language_id": "go",
        "extensions": [".go"],
    },
    "java": {
        "command": ["jdtls"],
        "language_id": "java",
        "extensions": [".java"],
    },
    "ruby": {
        "command": ["solargraph", "stdio"],
        "language_id": "ruby",
        "extensions": [".rb"],
    },
    "c": {
        "command": ["clangd"],
        "language_id": "c",
        "extensions": [".c"],
    },
    "cpp": {
        "command": ["clangd"],
        "language_id": "cpp",
        "extensions": [".cpp", ".cc"],
    },
}

# Map file extensions to language keys
EXTENSION_TO_LANGUAGE: dict[str, str] = {}
for _lang, _cfg in LSP_SERVER_DEFAULTS.items():
    for _ext in _cfg["extensions"]:
        EXTENSION_TO_LANGUAGE[_ext] = _lang

# Project file indicators for auto-detection
PROJECT_INDICATORS: dict[str, list[str]] = {
    "python": ["pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile"],
    "typescript": ["tsconfig.json"],
    "javascript": ["package.json"],
    "rust": ["Cargo.toml"],
    "go": ["go.mod"],
    "java": ["pom.xml", "build.gradle", "build.gradle.kts"],
    "ruby": ["Gemfile"],
    "c": ["CMakeLists.txt", "Makefile"],
    "cpp": ["CMakeLists.txt", "Makefile"],
}


class LspManager:
    """Manages LSP server clients for a project.

    Created once per Grimoire session. Detects languages, starts servers,
    provides diagnostics to tools.
    """

    def __init__(self, cwd: str, config_overrides: dict[str, dict] | None = None) -> None:
        self.cwd = cwd
        self.root_uri = Path(cwd).as_uri()
        self._config_overrides = config_overrides or {}
        self._clients: dict[str, LspClient] = {}
        self._diagnostics = DiagnosticsStore()
        self._started = False
        self._file_versions: dict[str, int] = {}

    async def start(self) -> None:
        """Detect languages and start LSP servers."""
        if self._started:
            return
        self._started = True

        languages = self._detect_languages()
        logger.debug("LSP auto-detected languages: %s", languages)

        # Add languages from config overrides that are explicitly enabled
        for lang, override in self._config_overrides.items():
            if override.get("enabled", True) and lang not in languages:
                languages.append(lang)

        # Start servers concurrently
        tasks = []
        for language in languages:
            # Check if explicitly disabled in overrides
            override = self._config_overrides.get(language, {})
            if not override.get("enabled", True):
                logger.debug("LSP %s disabled by config", language)
                continue

            command = self._resolve_command(language)
            if not command:
                logger.debug("LSP %s: no server binary found on PATH", language)
                continue

            tasks.append(self._start_client(language, command))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        started = self.active_servers
        if started:
            logger.info("LSP servers started: %s", ", ".join(started))
        else:
            logger.debug("No LSP servers started (none found on PATH)")

    async def stop(self) -> None:
        """Stop all running LSP clients gracefully."""
        tasks = [client.stop() for client in self._clients.values()]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._clients.clear()
        self._diagnostics.clear()
        self._started = False

    async def _start_client(self, language: str, command: list[str]) -> None:
        """Start a single LSP client."""
        try:
            client = LspClient(
                name=language,
                command=command,
                root_uri=self.root_uri,
                on_diagnostics=self._on_diagnostics,
            )
            await client.start()
            self._clients[language] = client
            logger.info("LSP %s started: %s", language, " ".join(command))
        except Exception:
            logger.warning("LSP %s failed to start: %s", language, " ".join(command), exc_info=True)

    def _detect_languages(self) -> list[str]:
        """Auto-detect which languages are used in this project."""
        detected = []
        cwd_path = Path(self.cwd)
        for language, indicators in PROJECT_INDICATORS.items():
            for indicator in indicators:
                if (cwd_path / indicator).exists():
                    if language not in detected:
                        detected.append(language)
                    break
        return detected

    def _resolve_command(self, language: str) -> list[str] | None:
        """Get the command for a language server.

        Priority: config override → default command → alt commands → None
        """
        # Config override
        override = self._config_overrides.get(language, {})
        cmd = override.get("command")
        if cmd:
            if isinstance(cmd, str):
                cmd = cmd.split()
            return cmd

        # Default
        defaults = LSP_SERVER_DEFAULTS.get(language)
        if not defaults:
            return None

        if shutil.which(defaults["command"][0]):
            return defaults["command"]

        # Alternates
        for alt in defaults.get("alt_commands", []):
            if shutil.which(alt[0]):
                return alt

        return None

    def _on_diagnostics(self, uri: str, diagnostics: list[dict]) -> None:
        """Callback invoked by LspClient when publishDiagnostics arrives."""
        self._diagnostics.update(uri, diagnostics)

    def _client_for_path(self, path: str) -> tuple[LspClient, str] | None:
        """Find the LSP client and language for a file path, or None."""
        ext = Path(path).suffix
        language = EXTENSION_TO_LANGUAGE.get(ext)
        if not language or language not in self._clients:
            return None
        client = self._clients[language]
        if not client.is_running:
            return None
        return client, language

    async def notify_file_changed(self, path: str) -> None:
        """Notify the appropriate LSP server that a file was changed."""
        result = self._client_for_path(path)
        if not result:
            return
        client, language = result

        resolved = str(Path(path).resolve())
        uri = Path(resolved).as_uri()
        language_id = LSP_SERVER_DEFAULTS.get(language, {}).get("language_id", language)

        try:
            text = Path(resolved).read_text()
        except Exception:
            return

        version = self._file_versions.get(resolved, 0) + 1
        self._file_versions[resolved] = version

        try:
            if not client.is_file_open(uri):
                await client.notify_did_open(uri, language_id, text)
            else:
                await client.notify_did_change(uri, text, version=version)
            await client.notify_did_save(uri)
        except Exception:
            logger.debug("LSP %s: failed to notify file change for %s", language, path, exc_info=True)

    async def get_diagnostics_after_change(self, path: str, timeout: float = 5.0) -> str | None:
        """Notify LSP of a file change and wait for diagnostics.

        Returns formatted diagnostics string, or None if unavailable.
        """
        result = self._client_for_path(path)
        if not result:
            return None
        client, _language = result

        # Clear event before sending changes to avoid missing fast responses
        client.prepare_for_diagnostics()
        await self.notify_file_changed(path)
        await client.wait_for_diagnostics(timeout=timeout)
        return self._diagnostics.format_for_tool_result(path)

    def get_diagnostics(self, path: str | None = None) -> str:
        """Get current diagnostics (for the Diagnostics tool)."""
        if path:
            result = self._diagnostics.format_for_tool_result(path)
            return result or "No diagnostics for this file."
        return self._diagnostics.format_all(cwd=self.cwd)

    @property
    def active_servers(self) -> list[str]:
        """List of currently running server names."""
        return [name for name, client in self._clients.items() if client.is_running]

    def detected_languages(self) -> list[str]:
        """Public wrapper for language auto-detection."""
        return self._detect_languages()

    def get_client_command(self, language: str) -> list[str] | None:
        """Get the command used by an active client, or None."""
        client = self._clients.get(language)
        return client.command if client else None

    @staticmethod
    def check_server_availability(language: str) -> tuple[list[str] | None, str | None]:
        """Check if a language server is available on PATH.

        Returns (resolved_command, alt_binary_name) where alt_binary_name
        is set if the primary wasn't found but a fallback was.
        """
        defaults = LSP_SERVER_DEFAULTS.get(language)
        if not defaults:
            return None, None

        if shutil.which(defaults["command"][0]):
            return defaults["command"], None

        for alt in defaults.get("alt_commands", []):
            if shutil.which(alt[0]):
                return alt, alt[0]

        return None, None
