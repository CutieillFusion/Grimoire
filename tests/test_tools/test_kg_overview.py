"""Tests for the ArchOverview tool."""

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.services.kg_indexer import sync_project
from grimoire.tools.kg_overview import ArchOverviewInput, ArchOverviewTool


@pytest.fixture
def indexed_project(tmp_path):
    """Create and index a multi-file project."""
    (tmp_path / "a.py").write_text(
        "class Foo:\n    def bar(self):\n        pass\n\ndef baz():\n    pass\n"
    )
    (tmp_path / "b.py").write_text("def helper():\n    pass\n")
    sync_project(tmp_path)
    return tmp_path


def _ctx_for(path):
    return ToolUseContext(cwd=str(path))


@pytest.mark.asyncio
async def test_arch_overview_with_data(indexed_project):
    tool = ArchOverviewTool()
    result = await tool.call(ArchOverviewInput(), _ctx_for(indexed_project))

    assert not result.is_error
    assert "Project Architecture Overview" in result.content
    assert "python" in result.content
    assert "2" in result.content  # 2 files


@pytest.mark.asyncio
async def test_arch_overview_shows_symbol_counts(indexed_project):
    tool = ArchOverviewTool()
    result = await tool.call(ArchOverviewInput(), _ctx_for(indexed_project))

    # Should show function and class counts
    assert "function" in result.content
    assert "class" in result.content


@pytest.mark.asyncio
async def test_arch_overview_no_index(tmp_path):
    tool = ArchOverviewTool()
    result = await tool.call(ArchOverviewInput(), _ctx_for(tmp_path))

    assert result.is_error
    assert "IndexSync" in result.content


@pytest.mark.asyncio
async def test_arch_overview_empty_project(tmp_path):
    """An indexed but empty project should show zeros, not error."""
    sync_project(tmp_path)

    tool = ArchOverviewTool()
    result = await tool.call(ArchOverviewInput(), _ctx_for(tmp_path))

    assert not result.is_error
    assert "0" in result.content
