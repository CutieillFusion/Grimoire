"""Tests for the SymbolSearch tool."""

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.services.kg_indexer import sync_project
from grimoire.tools.kg_search import SymbolSearchInput, SymbolSearchTool


@pytest.fixture
def indexed_project(tmp_path):
    """Create a small project and index it."""
    (tmp_path / "a.py").write_text(
        "class MyClass:\n    def my_method(self):\n        pass\n\ndef standalone():\n    pass\n"
    )
    sync_project(tmp_path)
    return tmp_path


@pytest.fixture
def ctx(tmp_path):
    return ToolUseContext(cwd=str(tmp_path))


def _ctx_for(path):
    return ToolUseContext(cwd=str(path))


@pytest.mark.asyncio
async def test_symbol_search_by_name(indexed_project):
    tool = SymbolSearchTool()
    result = await tool.call(
        SymbolSearchInput(query="MyClass"),
        _ctx_for(indexed_project),
    )
    assert not result.is_error
    assert "MyClass" in result.content


@pytest.mark.asyncio
async def test_symbol_search_by_kind(indexed_project):
    tool = SymbolSearchTool()
    result = await tool.call(
        SymbolSearchInput(kind="class"),
        _ctx_for(indexed_project),
    )
    assert not result.is_error
    assert "MyClass" in result.content
    assert "standalone" not in result.content


@pytest.mark.asyncio
async def test_symbol_search_no_results(indexed_project):
    tool = SymbolSearchTool()
    result = await tool.call(
        SymbolSearchInput(query="nonexistent_xyz"),
        _ctx_for(indexed_project),
    )
    assert "No symbols found" in result.content


@pytest.mark.asyncio
async def test_symbol_search_no_index(ctx, tmp_path):
    tool = SymbolSearchTool()
    result = await tool.call(SymbolSearchInput(query="anything"), ctx)
    assert result.is_error
    assert "IndexSync" in result.content
