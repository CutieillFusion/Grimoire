"""Skill registry and definitions — reusable prompt templates for inline injection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from grimoire.skills.loader import load_skills


@dataclass
class SkillDefinition:
    """A skill loaded from a .md file."""

    name: str
    description: str
    prompt_content: str  # markdown body — the prompt to inject
    allowed_tools: list[str] = field(default_factory=list)
    argument_hint: str | None = None
    model: str | None = None
    source: Literal["user", "project"] = "project"


class SkillRegistry:
    """Registry of available skills."""

    def __init__(self) -> None:
        self._skills: dict[str, SkillDefinition] = {}

    def register(self, skill: SkillDefinition) -> None:
        self._skills[skill.name] = skill

    def get(self, name: str) -> SkillDefinition | None:
        return self._skills.get(name)

    def all(self) -> list[SkillDefinition]:
        return list(self._skills.values())

    def available_descriptions(self) -> str:
        """Format skill listing for inclusion in tool descriptions or system prompts."""
        if not self._skills:
            return ""
        lines = []
        for skill in sorted(self._skills.values(), key=lambda s: s.name):
            hint = f" {skill.argument_hint}" if skill.argument_hint else ""
            lines.append(f"- {skill.name}{hint}: {skill.description}")
        return "\n".join(lines)

    def __len__(self) -> int:
        return len(self._skills)

    def __contains__(self, name: str) -> bool:
        return name in self._skills


def create_skill_registry(cwd: str) -> SkillRegistry:
    """Create and populate the skill registry from disk."""
    registry = SkillRegistry()
    load_skills(registry, cwd)
    return registry
