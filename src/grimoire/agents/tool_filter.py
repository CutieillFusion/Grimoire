"""Tool filtering for sub-agents — 3-layer filtering pipeline."""

from __future__ import annotations

from grimoire.core.agent_def import AgentDefinition
from grimoire.core.tool import ToolRegistry

# Layer 1: Always excluded from sub-agents (prevents recursion + UI-only tools)
AGENT_DISALLOWED_TOOLS = frozenset({
    "Agent",          # prevent recursive sub-agent spawning
    "Skill",          # skills are inline — meaningless in sub-agent context
    "AskUser",        # sub-agents can't prompt the user
    "ExitPairMode",   # UI mode tools — meaningless in sub-agent context
    "ExitPlanMode",
})

# Layer 3: Background/async agents only get these tools
ASYNC_ALLOWED_TOOLS = frozenset({
    "Read", "Glob", "Grep", "Bash",
    "Edit", "Write",
    "WebSearch", "WebFetch",
    "IndexSync", "SymbolSearch", "GetSnippet", "ArchOverview",
    "Diagnostics",
})


def filter_tools_for_agent(
    parent_registry: ToolRegistry,
    agent_def: AgentDefinition,
    is_async: bool = False,
) -> ToolRegistry:
    """Build a filtered ToolRegistry for a sub-agent.

    Three-layer filtering:
    1. Remove globally disallowed tools (Agent recursion, UI tools)
    2. Apply agent definition's tools allowlist and disallowed_tools denylist
    3. For async agents, restrict to ASYNC_ALLOWED_TOOLS
    """
    filtered = ToolRegistry()

    # Determine the agent's allowlist (None or ["*"] means all tools)
    has_allowlist = (
        agent_def.tools is not None
        and agent_def.tools != ["*"]
        and len(agent_def.tools) > 0
    )
    allowlist = set(agent_def.tools) if has_allowlist else None

    # Build the denylist from agent definition
    denylist = set(agent_def.disallowed_tools) if agent_def.disallowed_tools else set()

    for tool in parent_registry.all():
        if tool.name in AGENT_DISALLOWED_TOOLS:
            continue
        if allowlist is not None and tool.name not in allowlist:
            continue
        if tool.name in denylist:
            continue
        if is_async and tool.name not in ASYNC_ALLOWED_TOOLS:
            continue
        filtered.register(tool)

    return filtered
