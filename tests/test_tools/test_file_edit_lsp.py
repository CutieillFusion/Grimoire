"""Tests for FileEditTool with LSP diagnostics integration."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.tools.file_edit import FileEditInput, FileEditTool


@pytest.fixture
def tool():
    return FileEditTool()


@pytest.fixture
def sample_file(tmp_path):
    f = tmp_path / "test.py"
    f.write_text("x = 1\ny = 2\n")
    return f


class TestFileEditWithLsp:
    @pytest.mark.asyncio
    async def test_edit_works_without_lsp_manager(self, tool, sample_file, tmp_path):
        """Tools work identically when no LSP manager is set."""
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=None)
        inp = FileEditInput(
            file_path=str(sample_file),
            old_string="x = 1",
            new_string="x = 42",
        )
        result = await tool.call(inp, context)
        assert not result.is_error
        assert "Successfully edited" in result.content
        assert "Diagnostics" not in result.content

    @pytest.mark.asyncio
    async def test_edit_appends_diagnostics(self, tool, sample_file, tmp_path):
        """When LSP returns diagnostics, they are appended to the result."""
        mock_manager = AsyncMock()
        mock_manager.get_diagnostics_after_change.return_value = (
            "\n\n--- Diagnostics ---\nError (pyright) line 1:1: Type error"
        )
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = FileEditInput(
            file_path=str(sample_file),
            old_string="x = 1",
            new_string="x = 42",
        )
        result = await tool.call(inp, context)
        assert not result.is_error
        assert "Successfully edited" in result.content
        assert "--- Diagnostics ---" in result.content
        assert "Type error" in result.content

    @pytest.mark.asyncio
    async def test_edit_no_diagnostics_returned(self, tool, sample_file, tmp_path):
        """When LSP returns no diagnostics, result is unchanged."""
        mock_manager = AsyncMock()
        mock_manager.get_diagnostics_after_change.return_value = None
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = FileEditInput(
            file_path=str(sample_file),
            old_string="x = 1",
            new_string="x = 42",
        )
        result = await tool.call(inp, context)
        assert "Successfully edited" in result.content
        assert "Diagnostics" not in result.content

    @pytest.mark.asyncio
    async def test_edit_lsp_error_graceful_degradation(self, tool, sample_file, tmp_path):
        """If LSP throws an exception, the edit still succeeds."""
        mock_manager = AsyncMock()
        mock_manager.get_diagnostics_after_change.side_effect = RuntimeError("LSP crashed")
        context = ToolUseContext(cwd=str(tmp_path), lsp_manager=mock_manager)

        inp = FileEditInput(
            file_path=str(sample_file),
            old_string="x = 1",
            new_string="x = 42",
        )
        result = await tool.call(inp, context)
        assert not result.is_error
        assert "Successfully edited" in result.content
