"""Load skill definitions from markdown files with YAML frontmatter."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from grimoire.constants.identity import CONFIG_DIR_NAME
from grimoire.utils.frontmatter import split_frontmatter

if TYPE_CHECKING:
    from grimoire.skills import SkillDefinition, SkillRegistry

SKILLS_DIR_NAME = "skills"

logger = logging.getLogger(__name__)


def load_skills(registry: SkillRegistry, cwd: str) -> None:
    """Load skill definitions from user and project directories.

    Source priority: project overrides user (by skill name).
    Locations searched:
    - ~/.grimoire/skills/*.md  (user)
    - <project>/.grimoire/skills/*.md  (project)
    """
    # User skills (lower priority)
    user_skills_dir = Path.home() / CONFIG_DIR_NAME / SKILLS_DIR_NAME
    _load_skills_from_dir(registry, user_skills_dir, source="user")

    # Project skills (higher priority — overwrites user skills with same name)
    project_skills_dir = Path(cwd) / CONFIG_DIR_NAME / SKILLS_DIR_NAME
    _load_skills_from_dir(registry, project_skills_dir, source="project")


def _load_skills_from_dir(
    registry: SkillRegistry, directory: Path, source: str
) -> None:
    """Load all .md files from a directory as skill definitions."""
    if not directory.is_dir():
        return

    for md_file in sorted(directory.glob("*.md")):
        skill = _parse_skill_file(md_file, source)
        if skill:
            registry.register(skill)


def _parse_skill_file(path: Path, source: str) -> SkillDefinition | None:
    """Parse a markdown file with YAML frontmatter into a SkillDefinition.

    Expected format:
    ```
    ---
    name: my-skill
    description: What this skill does
    allowed-tools: [Read, Grep, Bash]
    argument-hint: "<file-path>"
    model: sonnet
    ---

    Prompt content goes here. Use $ARGS for argument substitution.
    ```
    """
    from grimoire.skills import SkillDefinition

    try:
        text = path.read_text()
    except OSError as e:
        logger.warning("Failed to read skill file %s: %s", path, e)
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
        logger.warning("Skill file %s missing required 'name' in frontmatter", path)
        return None
    if not description or not isinstance(description, str):
        logger.warning("Skill file %s missing required 'description' in frontmatter", path)
        return None

    prompt_content = body.strip()
    if not prompt_content:
        logger.warning("Skill file %s has no prompt content", path)
        return None

    # Parse optional fields
    allowed_tools = meta.get("allowed-tools", [])
    if isinstance(allowed_tools, str):
        allowed_tools = [allowed_tools]
    elif not isinstance(allowed_tools, list):
        allowed_tools = []

    argument_hint = meta.get("argument-hint")
    if argument_hint is not None:
        argument_hint = str(argument_hint).strip() or None

    model = meta.get("model")
    if model is not None:
        model = str(model).strip() or None

    return SkillDefinition(
        name=name,
        description=description,
        prompt_content=prompt_content,
        allowed_tools=allowed_tools,
        argument_hint=argument_hint,
        model=model,
        source=source,
    )


