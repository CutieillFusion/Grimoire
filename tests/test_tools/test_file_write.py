"""Tests for FileWrite tool."""

import pytest

from grimoire.tools.file_write import FileWriteInput, FileWriteTool


@pytest.mark.asyncio
async def test_write_new_file(tool_context, tmp_path):
    tool = FileWriteTool()
    path = str(tmp_path / "new.txt")
    result = await tool.call(FileWriteInput(file_path=path, content="hello world"), tool_context)
    assert not result.is_error
    assert (tmp_path / "new.txt").read_text() == "hello world"


@pytest.mark.asyncio
async def test_write_creates_parent_dirs(tool_context, tmp_path):
    tool = FileWriteTool()
    path = str(tmp_path / "a" / "b" / "c.txt")
    result = await tool.call(FileWriteInput(file_path=path, content="deep"), tool_context)
    assert not result.is_error
    assert (tmp_path / "a" / "b" / "c.txt").read_text() == "deep"


@pytest.mark.asyncio
async def test_write_overwrites_existing(tool_context, sample_file):
    tool = FileWriteTool()
    result = await tool.call(
        FileWriteInput(file_path=str(sample_file), content="replaced"), tool_context
    )
    assert not result.is_error
    assert sample_file.read_text() == "replaced"
