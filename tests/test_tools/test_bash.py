"""Tests for Bash tool and read-only command detection."""

import pytest

from grimoire.tools.bash import BashInput, BashTool, is_command_readonly


class TestIsCommandReadonly:
    def test_safe_single_commands(self):
        for cmd in ["ls", "cat file.txt", "head -5 f", "pwd", "whoami", "date"]:
            assert is_command_readonly(cmd), f"{cmd} should be read-only"

    def test_safe_git_commands(self):
        for cmd in ["git status", "git log --oneline -5", "git diff", "git branch"]:
            assert is_command_readonly(cmd), f"{cmd} should be read-only"

    def test_unsafe_git_commands(self):
        for cmd in ["git push", "git commit -m x", "git reset --hard", "git checkout ."]:
            assert not is_command_readonly(cmd), f"{cmd} should NOT be read-only"

    def test_unsafe_commands(self):
        for cmd in ["rm file", "rm -rf /", "mkdir dir", "touch f", "mv a b", "cp a b"]:
            assert not is_command_readonly(cmd), f"{cmd} should NOT be read-only"

    def test_redirects_are_unsafe(self):
        assert not is_command_readonly("echo hello > file.txt")
        assert not is_command_readonly("cat a >> b")

    def test_pipes_all_safe(self):
        assert is_command_readonly("ls | grep py")
        assert is_command_readonly("cat file.txt | sort | uniq")
        assert is_command_readonly("find . -name '*.py' | head")

    def test_pipes_with_unsafe(self):
        assert not is_command_readonly("cat file | tee output.txt")

    def test_chain_operators(self):
        assert is_command_readonly("ls && pwd")
        assert not is_command_readonly("ls && rm file")

    def test_empty_command(self):
        assert is_command_readonly("")
        assert is_command_readonly("   ")


@pytest.mark.asyncio
async def test_bash_executes_command(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="echo hello"), tool_context)
    assert not result.is_error
    assert "hello" in result.content


@pytest.mark.asyncio
async def test_bash_captures_stderr(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="echo err >&2"), tool_context)
    assert "err" in result.content


@pytest.mark.asyncio
async def test_bash_exit_code(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="exit 1"), tool_context)
    assert result.is_error
    assert "Exit code: 1" in result.content


@pytest.mark.asyncio
async def test_bash_timeout(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="sleep 10", timeout=500), tool_context)
    assert result.is_error
    assert "timed out" in result.content
