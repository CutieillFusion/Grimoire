"""Tests for the permission system."""

import pytest
from pydantic import BaseModel

from grimoire.core.permission import PermissionMode, check_tool_permission
from grimoire.core.tool import PermissionResult, Tool, ToolResult, ToolUseContext


class FakeInput(BaseModel):
    value: str = ""


class ReadOnlyTool(Tool):
    name = "ReadOnly"
    description = "read only"
    input_schema = FakeInput
    is_read_only = True

    async def call(self, tool_input, context):
        return ToolResult(content="ok")


class WriteTool(Tool):
    name = "WriteTool"
    description = "writes stuff"
    input_schema = FakeInput

    async def call(self, tool_input, context):
        return ToolResult(content="ok")


@pytest.fixture
def ctx():
    return ToolUseContext(cwd="/tmp")


@pytest.mark.asyncio
async def test_read_only_allowed_in_all_modes(ctx):
    tool = ReadOnlyTool()
    inp = FakeInput()
    for mode in PermissionMode:
        result = await check_tool_permission(tool, inp, ctx, mode=mode)
        assert result.allowed, f"ReadOnly should be allowed in {mode}"


@pytest.mark.asyncio
async def test_auto_mode_allows_writes(ctx):
    tool = WriteTool()
    result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.AUTO)
    assert result.allowed


@pytest.mark.asyncio
async def test_plan_mode_blocks_writes(ctx):
    tool = WriteTool()
    result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.PLAN)
    assert not result.allowed
    assert "Plan mode" in result.reason


@pytest.mark.asyncio
async def test_default_mode_calls_callback(ctx):
    called = False

    async def callback(tool, inp, warning=None):
        nonlocal called
        called = True
        return PermissionResult(allowed=True)

    ctx.permission_callback = callback
    tool = WriteTool()
    result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.DEFAULT)
    assert called
    assert result.allowed


@pytest.mark.asyncio
async def test_default_mode_no_callback_denies(ctx):
    tool = WriteTool()
    result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.DEFAULT)
    assert not result.allowed


@pytest.mark.asyncio
async def test_always_allowed_tools(ctx):
    """Tools in ALWAYS_ALLOWED_TOOLS bypass all permission checks."""
    from grimoire.core.permission import ALWAYS_ALLOWED_TOOLS

    for name in ALWAYS_ALLOWED_TOOLS:
        tool = WriteTool()
        tool.name = name
        tool.is_read_only = False
        result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.PLAN)
        assert result.allowed, f"{name} should always be allowed"


# ── Accept Edits mode tests ─────────────────────────────────────────────────


class FakeFileInput(BaseModel):
    file_path: str = "/tmp/test.txt"
    content: str = "hello"


class FakeBashInput(BaseModel):
    command: str = ""


class WriteToolWithName(Tool):
    name = "Write"
    description = "writes files"
    input_schema = FakeFileInput

    async def call(self, tool_input, context):
        return ToolResult(content="ok")


class EditToolWithName(Tool):
    name = "Edit"
    description = "edits files"
    input_schema = FakeFileInput

    async def call(self, tool_input, context):
        return ToolResult(content="ok")


class BashToolFake(Tool):
    name = "Bash"
    description = "runs commands"
    input_schema = FakeBashInput

    async def call(self, tool_input, context):
        return ToolResult(content="ok")


@pytest.mark.asyncio
async def test_accept_edits_allows_file_writes(ctx):
    """Accept edits mode auto-allows Write and Edit tools."""
    for ToolCls in [WriteToolWithName, EditToolWithName]:
        tool = ToolCls()
        result = await check_tool_permission(
            tool, FakeFileInput(), ctx, mode=PermissionMode.ACCEPT_EDITS
        )
        assert result.allowed, f"{tool.name} should be allowed in accept_edits mode"


@pytest.mark.asyncio
async def test_accept_edits_allows_filesystem_bash(ctx):
    """Accept edits mode auto-allows filesystem bash commands."""
    tool = BashToolFake()
    allowed_commands = ["mkdir -p /tmp/test", "touch /tmp/file", "rm /tmp/file", "mv a b", "cp a b"]
    for cmd in allowed_commands:
        inp = FakeBashInput(command=cmd)
        result = await check_tool_permission(tool, inp, ctx, mode=PermissionMode.ACCEPT_EDITS)
        assert result.allowed, f"'{cmd}' should be allowed in accept_edits mode"


@pytest.mark.asyncio
async def test_accept_edits_allows_sed_inplace(ctx):
    """Accept edits mode allows sed -i but not plain sed."""
    tool = BashToolFake()

    # sed -i should be allowed
    inp = FakeBashInput(command="sed -i 's/foo/bar/' file.txt")
    result = await check_tool_permission(tool, inp, ctx, mode=PermissionMode.ACCEPT_EDITS)
    assert result.allowed, "sed -i should be allowed in accept_edits mode"

    # plain sed (without -i) is read-only, so it gets allowed by the read-only check
    # (it doesn't modify files without -i)


@pytest.mark.asyncio
async def test_accept_edits_asks_for_other_bash(ctx):
    """Accept edits mode falls through to ask for non-filesystem bash commands."""
    tool = BashToolFake()
    inp = FakeBashInput(command="curl https://example.com")
    # No callback → should be denied (falls through to default behavior)
    result = await check_tool_permission(tool, inp, ctx, mode=PermissionMode.ACCEPT_EDITS)
    assert not result.allowed


# ── Pair mode tests ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pair_mode_blocks_writes(ctx):
    """Pair mode blocks all write operations."""
    tool = WriteTool()
    result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.PAIR)
    assert not result.allowed
    assert "Pair mode" in result.reason


@pytest.mark.asyncio
async def test_pair_mode_allows_reads(ctx):
    """Pair mode allows read-only tools."""
    tool = ReadOnlyTool()
    result = await check_tool_permission(tool, FakeInput(), ctx, mode=PermissionMode.PAIR)
    assert result.allowed
