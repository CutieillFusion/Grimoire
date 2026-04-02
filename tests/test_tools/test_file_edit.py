"""Tests for FileEdit tool."""

import pytest

from grimoire.tools.file_edit import FileEditInput, FileEditTool


@pytest.mark.asyncio
async def test_edit_single_replacement(tool_context, sample_file):
    tool = FileEditTool()
    result = await tool.call(
        FileEditInput(
            file_path=str(sample_file),
            old_string="line 2",
            new_string="LINE TWO",
        ),
        tool_context,
    )
    assert not result.is_error
    assert "LINE TWO" in sample_file.read_text()
    assert "line 2" not in sample_file.read_text()


@pytest.mark.asyncio
async def test_edit_replace_all(tool_context, tmp_path):
    f = tmp_path / "repeat.txt"
    f.write_text("aaa bbb aaa ccc aaa")
    tool = FileEditTool()
    result = await tool.call(
        FileEditInput(
            file_path=str(f),
            old_string="aaa",
            new_string="XXX",
            replace_all=True,
        ),
        tool_context,
    )
    assert not result.is_error
    assert f.read_text() == "XXX bbb XXX ccc XXX"


@pytest.mark.asyncio
async def test_edit_string_not_found(tool_context, sample_file):
    tool = FileEditTool()
    result = await tool.call(
        FileEditInput(
            file_path=str(sample_file),
            old_string="nonexistent",
            new_string="x",
        ),
        tool_context,
    )
    assert result.is_error
    assert "not found" in result.content.lower()


@pytest.mark.asyncio
async def test_edit_ambiguous_match(tool_context, tmp_path):
    f = tmp_path / "ambig.txt"
    f.write_text("hello world hello")
    tool = FileEditTool()
    result = await tool.call(
        FileEditInput(file_path=str(f), old_string="hello", new_string="hi"),
        tool_context,
    )
    assert result.is_error
    assert "2 times" in result.content


@pytest.mark.asyncio
async def test_edit_same_string(tool_context, sample_file):
    tool = FileEditTool()
    result = await tool.call(
        FileEditInput(
            file_path=str(sample_file),
            old_string="line 1",
            new_string="line 1",
        ),
        tool_context,
    )
    assert result.is_error
    assert "identical" in result.content.lower()
