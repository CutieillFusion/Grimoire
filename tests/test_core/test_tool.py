"""Tests for tool base class and registry."""

from pydantic import BaseModel, Field

from grimoire.core.tool import PermissionResult, Tool, ToolRegistry, ToolResult, ToolUseContext


class DummyInput(BaseModel):
    value: str = Field(description="A test value")


class DummyTool(Tool):
    name = "Dummy"
    description = "A test tool"
    input_schema = DummyInput
    is_read_only = True
    is_concurrency_safe = True

    async def call(self, tool_input, context):
        return ToolResult(content=f"got: {tool_input.value}")


def test_tool_result_model():
    r = ToolResult(content="ok")
    assert r.content == "ok"
    assert r.is_error is False


def test_tool_result_error():
    r = ToolResult(content="bad", is_error=True)
    assert r.is_error is True


def test_permission_result_defaults():
    p = PermissionResult()
    assert p.allowed is True
    assert p.reason is None


def test_tool_registry_register_and_get():
    reg = ToolRegistry()
    tool = DummyTool()
    reg.register(tool)
    assert reg.get("Dummy") is tool
    assert reg.get("NotExist") is None


def test_tool_registry_contains():
    reg = ToolRegistry()
    reg.register(DummyTool())
    assert "Dummy" in reg
    assert "Other" not in reg


def test_tool_registry_len():
    reg = ToolRegistry()
    assert len(reg) == 0
    reg.register(DummyTool())
    assert len(reg) == 1


def test_tool_registry_to_api_schemas():
    reg = ToolRegistry()
    reg.register(DummyTool())
    schemas = reg.to_api_schemas()
    assert len(schemas) == 1
    s = schemas[0]
    assert s["name"] == "Dummy"
    assert s["description"] == "A test tool"
    assert "properties" in s["input_schema"]
    assert "value" in s["input_schema"]["properties"]


def test_tool_use_context():
    ctx = ToolUseContext(cwd="/tmp", debug=True)
    assert ctx.cwd == "/tmp"
    assert ctx.debug is True
