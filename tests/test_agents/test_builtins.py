"""Tests for built-in agent definitions."""

from grimoire.agents.builtins import register_builtin_agents
from grimoire.core.agent_def import AgentRegistry


def test_all_builtins_registered():
    reg = AgentRegistry()
    register_builtin_agents(reg)

    expected = {"general", "explore", "plan", "verify"}
    actual = {a.name for a in reg.all()}
    assert actual == expected


def test_general_agent():
    reg = AgentRegistry()
    register_builtin_agents(reg)
    agent = reg.get("general")

    assert agent.tools is None  # wildcard — all tools
    assert agent.model is None  # inherits parent
    assert agent.background is False


def test_explore_agent():
    reg = AgentRegistry()
    register_builtin_agents(reg)
    agent = reg.get("explore")

    assert agent.model == "haiku"
    assert "Read" in agent.tools
    assert "Grep" in agent.tools
    assert "READ-ONLY" in agent.system_prompt


def test_verify_agent():
    reg = AgentRegistry()
    register_builtin_agents(reg)
    agent = reg.get("verify")

    assert agent.background is True
    assert agent.model == "haiku"
    assert "PASS" in agent.system_prompt
    assert "FAIL" in agent.system_prompt
