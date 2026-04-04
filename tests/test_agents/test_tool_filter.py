"""Tests for the 3-layer tool filtering pipeline."""

from grimoire.agents.tool_filter import (
    AGENT_DISALLOWED_TOOLS,
    ASYNC_ALLOWED_TOOLS,
    filter_tools_for_agent,
)
from grimoire.core.agent_def import AgentDefinition
from grimoire.core.tool import Tool, ToolRegistry, ToolResult, ToolUseContext

from pydantic import BaseModel


# ── Helpers ──────────────────────────────────────────────────────────────

class _EmptyInput(BaseModel):
    pass


class _FakeTool(Tool):
    """Minimal tool for testing."""

    input_schema = _EmptyInput

    def __init__(self, name: str, read_only: bool = False):
        self.name = name
        self.description = f"Fake {name}"
        self.is_read_only = read_only
        self.is_concurrency_safe = read_only

    async def call(self, tool_input, context):
        return ToolResult(content="ok")


def _make_registry(*names: str) -> ToolRegistry:
    reg = ToolRegistry()
    for n in names:
        reg.register(_FakeTool(n, read_only=n in {"Read", "Glob", "Grep"}))
    return reg


def _agent(**kwargs) -> AgentDefinition:
    defaults = dict(name="test", description="test", system_prompt="p")
    defaults.update(kwargs)
    return AgentDefinition(**defaults)


# ── Tests ────────────────────────────────────────────────────────────────

def test_layer1_removes_disallowed():
    """Agent, AskUser, ExitPairMode, ExitPlanMode are always removed."""
    reg = _make_registry("Read", "Agent", "AskUser", "ExitPairMode", "ExitPlanMode", "Bash")
    filtered = filter_tools_for_agent(reg, _agent())

    names = {t.name for t in filtered.all()}
    assert names == {"Read", "Bash"}
    for disallowed in AGENT_DISALLOWED_TOOLS:
        assert disallowed not in names


def test_layer2_allowlist():
    """When agent defines a tools list, only those tools pass."""
    reg = _make_registry("Read", "Glob", "Grep", "Bash", "Write", "Edit")
    agent = _agent(tools=["Read", "Grep"])
    filtered = filter_tools_for_agent(reg, agent)

    names = {t.name for t in filtered.all()}
    assert names == {"Read", "Grep"}


def test_layer2_wildcard():
    """tools=None or ['*'] means all tools (after layer 1)."""
    reg = _make_registry("Read", "Bash", "Agent", "Write")

    for tools_val in [None, ["*"]]:
        agent = _agent(tools=tools_val)
        filtered = filter_tools_for_agent(reg, agent)
        names = {t.name for t in filtered.all()}
        assert "Read" in names
        assert "Bash" in names
        assert "Write" in names
        assert "Agent" not in names  # still removed by layer 1


def test_layer2_denylist():
    """disallowed_tools removes specific tools."""
    reg = _make_registry("Read", "Glob", "Grep", "Bash")
    agent = _agent(disallowed_tools=["Bash"])
    filtered = filter_tools_for_agent(reg, agent)

    names = {t.name for t in filtered.all()}
    assert "Bash" not in names
    assert "Read" in names


def test_layer3_async_restriction():
    """Async agents only get ASYNC_ALLOWED_TOOLS."""
    reg = _make_registry("Read", "Glob", "Grep", "Bash", "AskUser", "Agent", "ExitPairMode")
    agent = _agent()
    filtered = filter_tools_for_agent(reg, agent, is_async=True)

    names = {t.name for t in filtered.all()}
    # Should have Read, Glob, Grep, Bash (all in ASYNC_ALLOWED_TOOLS)
    assert names == {"Read", "Glob", "Grep", "Bash"}


def test_all_layers_combined():
    """All three layers work together."""
    reg = _make_registry("Read", "Glob", "Grep", "Bash", "Write", "Edit", "Agent", "AskUser")
    agent = _agent(tools=["Read", "Glob", "Write", "Agent"], disallowed_tools=["Write"])
    filtered = filter_tools_for_agent(reg, agent, is_async=True)

    names = {t.name for t in filtered.all()}
    # Read: in allowlist, in ASYNC_ALLOWED, not disallowed → passes
    # Glob: in allowlist, in ASYNC_ALLOWED, not disallowed → passes
    # Write: in allowlist, but in denylist → blocked by layer 2b
    # Agent: blocked by layer 1 (AGENT_DISALLOWED_TOOLS)
    # Grep, Bash, Edit: not in allowlist → blocked by layer 2a
    # AskUser: blocked by layer 1
    assert names == {"Read", "Glob"}


def test_empty_registry():
    reg = ToolRegistry()
    filtered = filter_tools_for_agent(reg, _agent())
    assert len(filtered) == 0
