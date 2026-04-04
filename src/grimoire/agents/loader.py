"""Load custom agent definitions from markdown files with YAML frontmatter."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from grimoire.constants.identity import CONFIG_DIR_NAME
from grimoire.core.agent_def import AgentDefinition, AgentRegistry
from grimoire.utils.frontmatter import split_frontmatter

AGENTS_DIR_NAME = "agents"

logger = logging.getLogger(__name__)


def load_custom_agents(registry: AgentRegistry, cwd: str) -> None:
    """Load custom agent definitions from user and project directories.

    Source priority: project overrides user (by agent name).
    Locations searched:
    - ~/.grimoire/agents/*.md  (user)
    - <project>/.grimoire/agents/*.md  (project)
    """
    # User agents (lower priority)
    user_agents_dir = Path.home() / CONFIG_DIR_NAME / AGENTS_DIR_NAME
    _load_agents_from_dir(registry, user_agents_dir, source="user")

    # Project agents (higher priority — overwrites user agents with same name)
    project_agents_dir = Path(cwd) / CONFIG_DIR_NAME / AGENTS_DIR_NAME
    _load_agents_from_dir(registry, project_agents_dir, source="project")


def _load_agents_from_dir(
    registry: AgentRegistry, directory: Path, source: str
) -> None:
    """Load all .md files from a directory as agent definitions."""
    if not directory.is_dir():
        return

    for md_file in sorted(directory.glob("*.md")):
        agent = _parse_agent_file(md_file, source)
        if agent:
            registry.register(agent)


def _parse_agent_file(path: Path, source: str) -> AgentDefinition | None:
    """Parse a markdown file with YAML frontmatter into an AgentDefinition.

    Expected format:
    ```
    ---
    name: my-agent
    description: When to use this agent
    tools: [Read, Grep, Glob]
    model: haiku
    max_turns: 30
    background: false
    ---

    System prompt content goes here...
    ```
    """
    try:
        text = path.read_text()
    except OSError as e:
        logger.warning("Failed to read agent file %s: %s", path, e)
        return None

    frontmatter, body = split_frontmatter(text)
    if frontmatter is None:
        return None

    try:
        meta = yaml.safe_load(frontmatter)
    except yaml.YAMLError as e:
        logger.warning("Invalid YAML frontmatter in %s: %s", path, e)
        return None

    if not isinstance(meta, dict):
        return None

    name = meta.get("name")
    description = meta.get("description")
    if not name or not isinstance(name, str):
        logger.warning("Agent file %s missing required 'name' in frontmatter", path)
        return None
    if not description or not isinstance(description, str):
        logger.warning("Agent file %s missing required 'description' in frontmatter", path)
        return None

    system_prompt = body.strip()
    if not system_prompt:
        logger.warning("Agent file %s has no system prompt content", path)
        return None

    # Parse optional fields
    tools = meta.get("tools")
    if tools is not None and not isinstance(tools, list):
        tools = None

    disallowed_tools = meta.get("disallowed_tools")
    if disallowed_tools is not None and not isinstance(disallowed_tools, list):
        disallowed_tools = None

    model = meta.get("model")
    if model is not None:
        model = str(model).strip() or None

    max_turns = meta.get("max_turns", 50)
    if not isinstance(max_turns, int) or max_turns < 1:
        max_turns = 50

    background = meta.get("background", False)
    if not isinstance(background, bool):
        background = str(background).lower() == "true"

    return AgentDefinition(
        name=name,
        description=description,
        system_prompt=system_prompt,
        tools=tools,
        disallowed_tools=disallowed_tools,
        model=model,
        max_turns=max_turns,
        background=background,
        source=source,
    )


