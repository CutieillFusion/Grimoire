"""Grimoire sub-agent system."""

from __future__ import annotations

from grimoire.agents.builtins import register_builtin_agents
from grimoire.agents.loader import load_custom_agents
from grimoire.core.agent_def import AgentRegistry


def create_agent_registry(cwd: str | None = None) -> AgentRegistry:
    """Create and populate the agent registry with built-in and custom agents."""
    registry = AgentRegistry()
    register_builtin_agents(registry)
    if cwd:
        load_custom_agents(registry, cwd)
    return registry
