"""Tests for FileWriteTool with LSP diagnostics integration."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.tools.file_write import FileWriteInput, FileWriteTool


@pytest.fixture
def tool():
    return FileWriteTool()


class TestFileWriteWithLsp:
    @pytest.mark.asyncio
    async def test_write_works_without_lsp_manager(self, tool, tmp_path):
        """Tools work identically when no LSP manager is set."""
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=None)
        inp = FileWriteInput(
            file_path=str(tmp_path / "test.py"),
            content="x = 1\n",
        )
        result = await tool.call(inp, context)
        assert not result.is_error
        assert "Successfully wrote" in result.content
        assert "Diagnostics" not in result.content

    @pytest.mark.asyncio
    async def test_write_appends_diagnostics(self, tool, tmp_path):
        """When LSP returns diagnostics, they are appended to the result."""
        mock_manager = AsyncMock()
        mock_manager.get_diagnostics_after_change.return_value = (
            "\n\n--- Diagnostics ---\nError (pyright) line 1:1: Type error"
        )
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = FileWriteInput(
            file_path=str(tmp_path / "test.py"),
            content="x: int = 'bad'\n",
        )
        result = await tool.call(inp, context)
        assert not result.is_error
        assert "Successfully wrote" in result.content
        assert "--- Diagnostics ---" in result.content
        assert "Type error" in result.content

    @pytest.mark.asyncio
    async def test_write_no_diagnostics_returned(self, tool, tmp_path):
        """When LSP returns no diagnostics, result is unchanged."""
        mock_manager = AsyncMock()
        mock_manager.get_diagnostics_after_change.return_value = None
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = FileWriteInput(
            file_path=str(tmp_path / "test.py"),
            content="x = 1\n",
        )
        result = await tool.call(inp, context)
        assert "Successfully wrote" in result.content
        assert "Diagnostics" not in result.content

    @pytest.mark.asyncio
    async def test_write_lsp_error_graceful_degradation(self, tool, tmp_path):
        """If LSP throws an exception, the write still succeeds."""
        mock_manager = AsyncMock()
        mock_manager.get_diagnostics_after_change.side_effect = RuntimeError("LSP crashed")
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = FileWriteInput(
            file_path=str(tmp_path / "test.py"),
            content="x = 1\n",
        )
        result = await tool.call(inp, context)
        assert not result.is_error
        assert "Successfully wrote" in result.content
