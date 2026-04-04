"""Tests for AgentDefinition and AgentRegistry."""

from grimoire.core.agent_def import AgentDefinition, AgentRegistry


def test_registry_register_and_get():
    reg = AgentRegistry()
    agent = AgentDefinition(name="test", description="A test agent", system_prompt="You are a test.")
    reg.register(agent)

    assert reg.get("test") is agent
    assert reg.get("nonexistent") is None


def test_registry_all():
    reg = AgentRegistry()
    a1 = AgentDefinition(name="a", description="A", system_prompt="p")
    a2 = AgentDefinition(name="b", description="B", system_prompt="p")
    reg.register(a1)
    reg.register(a2)

    assert len(reg) == 2
    assert set(a.name for a in reg.all()) == {"a", "b"}


def test_registry_contains():
    reg = AgentRegistry()
    reg.register(AgentDefinition(name="x", description="X", system_prompt="p"))

    assert "x" in reg
    assert "y" not in reg


def test_registry_overwrite():
    """Later registration with the same name overwrites the earlier one."""
    reg = AgentRegistry()
    reg.register(AgentDefinition(name="x", description="first", system_prompt="p1"))
    reg.register(AgentDefinition(name="x", description="second", system_prompt="p2"))

    assert len(reg) == 1
    assert reg.get("x").description == "second"


def test_available_descriptions():
    reg = AgentRegistry()
    reg.register(AgentDefinition(
        name="explore", description="Search the codebase", system_prompt="p", model="haiku",
    ))
    reg.register(AgentDefinition(
        name="verify", description="Check correctness", system_prompt="p", background=True,
    ))

    desc = reg.available_descriptions()
    assert "explore" in desc
    assert "haiku" in desc
    assert "background" in desc
    assert "verify" in desc


def test_available_descriptions_empty():
    reg = AgentRegistry()
    assert "No agents" in reg.available_descriptions()
