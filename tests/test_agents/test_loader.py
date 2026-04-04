"""Tests for the custom agent markdown loader."""

from pathlib import Path

from grimoire.agents.loader import _parse_agent_file, load_custom_agents
from grimoire.utils.frontmatter import split_frontmatter
from grimoire.core.agent_def import AgentRegistry


# ── Frontmatter splitting ────────────────────────────────────────────────

def testsplit_frontmatter_valid():
    fm, body = split_frontmatter("---\nname: test\n---\nHello world")
    assert fm == "name: test"
    assert "Hello world" in body


def testsplit_frontmatter_no_frontmatter():
    fm, body = split_frontmatter("Just regular markdown")
    assert fm is None
    assert body == "Just regular markdown"


def testsplit_frontmatter_unclosed():
    fm, body = split_frontmatter("---\nname: test\nNo closing")
    assert fm is None


# ── Agent file parsing ───────────────────────────────────────────────────

def test_parse_valid_agent(tmp_path):
    md = tmp_path / "test.md"
    md.write_text("---\nname: my-agent\ndescription: A helpful agent\n---\nYou are helpful.")

    agent = _parse_agent_file(md, "user")
    assert agent is not None
    assert agent.name == "my-agent"
    assert agent.description == "A helpful agent"
    assert agent.system_prompt == "You are helpful."
    assert agent.source == "user"


def test_parse_with_optional_fields(tmp_path):
    md = tmp_path / "test.md"
    md.write_text(
        "---\n"
        "name: custom\n"
        "description: Custom agent\n"
        "tools: [Read, Grep]\n"
        "model: haiku\n"
        "max_turns: 30\n"
        "background: true\n"
        "---\n"
        "System prompt here."
    )

    agent = _parse_agent_file(md, "project")
    assert agent is not None
    assert agent.tools == ["Read", "Grep"]
    assert agent.model == "haiku"
    assert agent.max_turns == 30
    assert agent.background is True
    assert agent.source == "project"


def test_parse_missing_name(tmp_path):
    md = tmp_path / "test.md"
    md.write_text("---\ndescription: No name\n---\nPrompt.")

    assert _parse_agent_file(md, "user") is None


def test_parse_missing_description(tmp_path):
    md = tmp_path / "test.md"
    md.write_text("---\nname: test\n---\nPrompt.")

    assert _parse_agent_file(md, "user") is None


def test_parse_empty_body(tmp_path):
    md = tmp_path / "test.md"
    md.write_text("---\nname: test\ndescription: desc\n---\n")

    assert _parse_agent_file(md, "user") is None


def test_parse_invalid_yaml(tmp_path):
    md = tmp_path / "test.md"
    md.write_text("---\n: invalid: yaml: [[\n---\nPrompt.")

    assert _parse_agent_file(md, "user") is None


def test_parse_no_frontmatter(tmp_path):
    md = tmp_path / "test.md"
    md.write_text("Just a plain markdown file.")

    assert _parse_agent_file(md, "user") is None


# ── Directory loading ────────────────────────────────────────────────────

def test_load_custom_agents_from_project(tmp_path):
    agents_dir = tmp_path / ".grimoire" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "helper.md").write_text(
        "---\nname: helper\ndescription: Helps\n---\nYou help."
    )

    registry = AgentRegistry()
    load_custom_agents(registry, str(tmp_path))

    assert registry.get("helper") is not None
    assert registry.get("helper").description == "Helps"


def test_project_overrides_user(tmp_path, monkeypatch):
    """Project agents override user agents with the same name."""
    user_home = tmp_path / "home"
    user_agents = user_home / ".grimoire" / "agents"
    user_agents.mkdir(parents=True)
    (user_agents / "shared.md").write_text(
        "---\nname: shared\ndescription: User version\n---\nUser prompt."
    )

    project = tmp_path / "project"
    proj_agents = project / ".grimoire" / "agents"
    proj_agents.mkdir(parents=True)
    (proj_agents / "shared.md").write_text(
        "---\nname: shared\ndescription: Project version\n---\nProject prompt."
    )

    monkeypatch.setattr(Path, "home", lambda: user_home)

    registry = AgentRegistry()
    load_custom_agents(registry, str(project))

    assert registry.get("shared").description == "Project version"


def test_nonexistent_dirs():
    """Loading from nonexistent directories is a no-op."""
    registry = AgentRegistry()
    load_custom_agents(registry, "/nonexistent/path")
    assert len(registry) == 0
