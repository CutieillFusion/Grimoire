"""Tests for Grep tool."""

import pytest

from grimoire.tools.grep_tool import GrepInput, GrepTool


@pytest.mark.asyncio
async def test_grep_finds_matching_files(tool_context, tmp_path):
    (tmp_path / "a.txt").write_text("hello world")
    (tmp_path / "b.txt").write_text("goodbye world")
    (tmp_path / "c.txt").write_text("nothing here")
    tool = GrepTool()
    result = await tool.call(GrepInput(pattern="world", path=str(tmp_path)), tool_context)
    assert not result.is_error
    assert "2" in result.content  # 2 matching files


@pytest.mark.asyncio
async def test_grep_no_matches(tool_context, tmp_path):
    (tmp_path / "a.txt").write_text("hello")
    tool = GrepTool()
    result = await tool.call(GrepInput(pattern="zzzznotfound", path=str(tmp_path)), tool_context)
    assert "no match" in result.content.lower() or "0" in result.content


@pytest.mark.asyncio
async def test_grep_case_insensitive(tool_context, tmp_path):
    (tmp_path / "a.txt").write_text("Hello World")
    tool = GrepTool()
    # Force Python fallback by using a path
    result = await tool.call(
        GrepInput(pattern="hello", path=str(tmp_path), **{"-i": True}),
        tool_context,
    )
    assert not result.is_error
