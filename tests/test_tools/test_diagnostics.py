"""Tests for the Diagnostics tool."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.tools.diagnostics import DiagnosticsInput, DiagnosticsTool


@pytest.fixture
def tool():
    return DiagnosticsTool()


@pytest.fixture
def context_no_lsp(tmp_path):
    return ToolUseContext(cwd=str(tmp_path), lsp_manager=None)


@pytest.fixture
def context_with_lsp(tmp_path):
    mock_manager = MagicMock()
    mock_manager.active_servers = ["python", "typescript"]
    mock_manager.get_diagnostics.return_value = "Error (pyright) line 10:1: Type mismatch"
    return ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)


class TestDiagnosticsTool:
    def test_tool_metadata(self, tool):
        assert tool.name == "Diagnostics"
        assert tool.is_read_only is True
        assert tool.is_concurrency_safe is True

    @pytest.mark.asyncio
    async def test_no_lsp_manager_returns_message(self, tool, context_no_lsp):
        inp = DiagnosticsInput()
        result = await tool.call(inp, context_no_lsp)
        assert "not available" in result.content
        assert result.is_error is False

    @pytest.mark.asyncio
    async def test_returns_diagnostics_for_all_files(self, tool, context_with_lsp):
        inp = DiagnosticsInput()
        result = await tool.call(inp, context_with_lsp)
        assert "python, typescript" in result.content
        assert "Type mismatch" in result.content
        context_with_lsp.lsp_manager.get_diagnostics.assert_called_once_with()

    @pytest.mark.asyncio
    async def test_returns_diagnostics_for_file(self, tool, context_with_lsp):
        inp = DiagnosticsInput(file_path="/test.py")
        result = await tool.call(inp, context_with_lsp)
        assert "Type mismatch" in result.content

    @pytest.mark.asyncio
    async def test_handles_exception(self, tool, tmp_path):
        mock_manager = MagicMock()
        mock_manager.active_servers = ["python"]
        mock_manager.get_diagnostics.side_effect = RuntimeError("boom")
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = DiagnosticsInput()
        result = await tool.call(inp, context)
        assert result.is_error is True
        assert "Error" in result.content
