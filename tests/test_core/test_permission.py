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
