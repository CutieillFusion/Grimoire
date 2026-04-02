"""Tests for Glob tool."""

import pytest

from grimoire.tools.glob_tool import GlobInput, GlobTool


@pytest.mark.asyncio
async def test_glob_finds_files(tool_context, tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.py").write_text("y")
    (tmp_path / "c.txt").write_text("z")
    tool = GlobTool()
    result = await tool.call(GlobInput(pattern="*.py"), tool_context)
    assert not result.is_error
    assert "2 file" in result.content
    assert "a.py" in result.content
    assert "b.py" in result.content


@pytest.mark.asyncio
async def test_glob_ignores_git_dir(tool_context, tmp_path):
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text("x")
    (tmp_path / "real.py").write_text("y")
    tool = GlobTool()
    result = await tool.call(GlobInput(pattern="**/*"), tool_context)
    assert "config" not in result.content
    assert "real.py" in result.content


@pytest.mark.asyncio
async def test_glob_nonexistent_dir(tool_context):
    tool = GlobTool()
    result = await tool.call(GlobInput(pattern="*.py", path="/nonexistent/dir"), tool_context)
    assert result.is_error
