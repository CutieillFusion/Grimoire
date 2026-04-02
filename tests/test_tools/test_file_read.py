"""Tests for FileRead tool."""

import pytest

from grimoire.tools.file_read import FileReadInput, FileReadTool


@pytest.mark.asyncio
async def test_read_existing_file(tool_context, sample_file):
    tool = FileReadTool()
    result = await tool.call(FileReadInput(file_path=str(sample_file)), tool_context)
    assert not result.is_error
    assert "line 1" in result.content
    assert "line 2" in result.content
    assert "1\t" in result.content  # line numbers


@pytest.mark.asyncio
async def test_read_with_offset_limit(tool_context, sample_file):
    tool = FileReadTool()
    result = await tool.call(
        FileReadInput(file_path=str(sample_file), offset=1, limit=1), tool_context
    )
    assert not result.is_error
    assert "line 2" in result.content
    assert "line 1" not in result.content


@pytest.mark.asyncio
async def test_read_nonexistent_file(tool_context):
    tool = FileReadTool()
    result = await tool.call(FileReadInput(file_path="/nonexistent/file.txt"), tool_context)
    assert result.is_error
    assert "not found" in result.content.lower()


@pytest.mark.asyncio
async def test_read_directory(tool_context, tmp_path):
    tool = FileReadTool()
    result = await tool.call(FileReadInput(file_path=str(tmp_path)), tool_context)
    assert result.is_error
    assert "directory" in result.content.lower()


@pytest.mark.asyncio
async def test_read_relative_path(tool_context, tmp_path):
    (tmp_path / "rel.txt").write_text("relative content")
    tool = FileReadTool()
    result = await tool.call(FileReadInput(file_path="rel.txt"), tool_context)
    assert not result.is_error
    assert "relative content" in result.content
