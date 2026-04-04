"""Tests for the IndexSync tool."""

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.services.kg_store import db_exists
from grimoire.tools.kg_sync import IndexSyncInput, IndexSyncTool


@pytest.fixture
def ctx(tmp_path):
    return ToolUseContext(cwd=str(tmp_path))


@pytest.mark.asyncio
async def test_index_sync_creates_index(ctx, tmp_path):
    (tmp_path / "a.py").write_text("def hello():\n    pass\n")

    tool = IndexSyncTool()
    result = await tool.call(IndexSyncInput(), ctx)

    assert not result.is_error
    assert "1 added" in result.content
    assert db_exists(tmp_path)


@pytest.mark.asyncio
async def test_index_sync_incremental(ctx, tmp_path):
    (tmp_path / "a.py").write_text("def v1():\n    pass\n")

    tool = IndexSyncTool()
    await tool.call(IndexSyncInput(), ctx)

    # Modify file
    (tmp_path / "a.py").write_text("def v2():\n    pass\n")
    result = await tool.call(IndexSyncInput(), ctx)

    assert not result.is_error
    assert "1 updated" in result.content


@pytest.mark.asyncio
async def test_index_sync_force(ctx, tmp_path):
    (tmp_path / "a.py").write_text("def foo():\n    pass\n")

    tool = IndexSyncTool()
    await tool.call(IndexSyncInput(), ctx)

    result = await tool.call(IndexSyncInput(force=True), ctx)
    assert not result.is_error
    assert "1 added" in result.content  # force treats everything as new


@pytest.mark.asyncio
async def test_index_sync_empty_dir(ctx, tmp_path):
    tool = IndexSyncTool()
    result = await tool.call(IndexSyncInput(), ctx)

    assert not result.is_error
    assert "0" in result.content
