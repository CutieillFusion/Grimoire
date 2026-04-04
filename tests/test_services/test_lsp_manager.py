"""Tests for LSP manager — auto-detection, command resolution, graceful degradation."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from grimoire.services.lsp_manager import (
    EXTENSION_TO_LANGUAGE,
    LSP_SERVER_DEFAULTS,
    PROJECT_INDICATORS,
    LspManager,
)


class TestDetectLanguages:
    def test_detects_python_from_pyproject(self, tmp_path):
        (tmp_path / "pyproject.toml").touch()
        manager = LspManager(cwd=str(tmp_path))
        detected = manager._detect_languages()
        assert "python" in detected

    def test_detects_rust_from_cargo(self, tmp_path):
        (tmp_path / "Cargo.toml").touch()
        manager = LspManager(cwd=str(tmp_path))
        detected = manager._detect_languages()
        assert "rust" in detected

    def test_detects_go_from_gomod(self, tmp_path):
        (tmp_path / "go.mod").touch()
        manager = LspManager(cwd=str(tmp_path))
        detected = manager._detect_languages()
        assert "go" in detected

    def test_detects_multiple_languages(self, tmp_path):
        (tmp_path / "pyproject.toml").touch()
        (tmp_path / "package.json").touch()
        manager = LspManager(cwd=str(tmp_path))
        detected = manager._detect_languages()
        assert "python" in detected
        assert "javascript" in detected

    def test_no_indicators_returns_empty(self, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        detected = manager._detect_languages()
        assert detected == []


class TestResolveCommand:
    def test_config_override_wins(self, tmp_path):
        manager = LspManager(
            cwd=str(tmp_path),
            config_overrides={"python": {"command": ["custom-lsp", "--stdio"]}},
        )
        cmd = manager._resolve_command("python")
        assert cmd == ["custom-lsp", "--stdio"]

    def test_config_override_string_split(self, tmp_path):
        manager = LspManager(
            cwd=str(tmp_path),
            config_overrides={"python": {"command": "custom-lsp --stdio"}},
        )
        cmd = manager._resolve_command("python")
        assert cmd == ["custom-lsp", "--stdio"]

    @patch("shutil.which", return_value=None)
    def test_returns_none_when_not_on_path(self, mock_which, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        cmd = manager._resolve_command("python")
        assert cmd is None

    @patch("shutil.which")
    def test_fallback_to_alt_command(self, mock_which, tmp_path):
        # pyright not found, pylsp found
        def which_side_effect(cmd):
            if cmd == "pylsp":
                return "/usr/bin/pylsp"
            return None

        mock_which.side_effect = which_side_effect
        manager = LspManager(cwd=str(tmp_path))
        cmd = manager._resolve_command("python")
        assert cmd == ["pylsp"]

    @patch("shutil.which", return_value="/usr/bin/gopls")
    def test_default_command_found(self, mock_which, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        cmd = manager._resolve_command("go")
        assert cmd == ["gopls"]

    def test_unknown_language_returns_none(self, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        cmd = manager._resolve_command("brainfuck")
        assert cmd is None


class TestStartStop:
    @pytest.mark.asyncio
    @patch("shutil.which", return_value=None)
    async def test_start_skips_missing_binaries(self, mock_which, tmp_path):
        (tmp_path / "pyproject.toml").touch()
        manager = LspManager(cwd=str(tmp_path))
        await manager.start()
        assert manager.active_servers == []
        await manager.stop()

    @pytest.mark.asyncio
    async def test_get_diagnostics_no_client(self, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        result = await manager.get_diagnostics_after_change(str(tmp_path / "test.py"))
        assert result is None

    @pytest.mark.asyncio
    async def test_get_diagnostics_returns_string(self, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        result = manager.get_diagnostics()
        assert "No diagnostics" in result

    @pytest.mark.asyncio
    async def test_get_diagnostics_for_file(self, tmp_path):
        manager = LspManager(cwd=str(tmp_path))
        result = manager.get_diagnostics(str(tmp_path / "test.py"))
        assert "No diagnostics" in result


class TestExtensionMapping:
    def test_python_extensions(self):
        assert EXTENSION_TO_LANGUAGE[".py"] == "python"

    def test_typescript_extensions(self):
        assert EXTENSION_TO_LANGUAGE[".ts"] == "typescript"
        assert EXTENSION_TO_LANGUAGE[".tsx"] == "typescript"

    def test_javascript_extensions(self):
        assert EXTENSION_TO_LANGUAGE[".js"] == "javascript"
        assert EXTENSION_TO_LANGUAGE[".jsx"] == "javascript"

    def test_rust_extensions(self):
        assert EXTENSION_TO_LANGUAGE[".rs"] == "rust"

    def test_go_extensions(self):
        assert EXTENSION_TO_LANGUAGE[".go"] == "go"

    def test_cpp_extensions(self):
        assert EXTENSION_TO_LANGUAGE[".cpp"] == "cpp"
        assert EXTENSION_TO_LANGUAGE[".cc"] == "cpp"
