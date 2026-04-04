"""Tests for the GetSnippet tool."""

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.services.kg_indexer import sync_project
from grimoire.services.kg_store import open_db, search_nodes
from grimoire.tools.kg_snippet import GetSnippetInput, GetSnippetTool


@pytest.fixture
def indexed_project(tmp_path):
    """Create a small project and index it."""
    (tmp_path / "a.py").write_text(
        "def my_func():\n    return 42\n\nclass MyClass:\n    pass\n"
    )
    sync_project(tmp_path)
    return tmp_path


def _ctx_for(path):
    return ToolUseContext(cwd=str(path))


@pytest.mark.asyncio
async def test_get_snippet_by_name(indexed_project):
    tool = GetSnippetTool()
    result = await tool.call(
        GetSnippetInput(name="my_func"),
        _ctx_for(indexed_project),
    )
    assert not result.is_error
    assert "my_func" in result.content
    assert "return 42" in result.content


@pytest.mark.asyncio
async def test_get_snippet_by_node_id(indexed_project):
    # Get a node ID first
    with open_db(indexed_project) as conn:
        nodes = search_nodes(conn, name_pattern="my_func")
        assert len(nodes) >= 1
        node_id = nodes[0].id

    tool = GetSnippetTool()
    result = await tool.call(
        GetSnippetInput(node_id=node_id),
        _ctx_for(indexed_project),
    )
    assert not result.is_error
    assert "my_func" in result.content


@pytest.mark.asyncio
async def test_get_snippet_with_context_lines(indexed_project):
    tool = GetSnippetTool()
    result = await tool.call(
        GetSnippetInput(name="MyClass", context_lines=1),
        _ctx_for(indexed_project),
    )
    assert not result.is_error
    # Should include surrounding lines
    assert "MyClass" in result.content


@pytest.mark.asyncio
async def test_get_snippet_not_found(indexed_project):
    tool = GetSnippetTool()
    result = await tool.call(
        GetSnippetInput(name="nonexistent_xyz"),
        _ctx_for(indexed_project),
    )
    assert result.is_error
    assert "not found" in result.content.lower()


@pytest.mark.asyncio
async def test_get_snippet_no_index(tmp_path):
    tool = GetSnippetTool()
    result = await tool.call(
        GetSnippetInput(name="anything"),
        _ctx_for(tmp_path),
    )
    assert result.is_error
    assert "IndexSync" in result.content
