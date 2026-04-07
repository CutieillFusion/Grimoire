"""Skill tool — invoke project-defined skills for inline prompt injection."""

from __future__ import annotations

import re
from typing import Any, TYPE_CHECKING

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext

_RE_ARGS = re.compile(r"\$ARGS\b")
_RE_ARG1 = re.compile(r"\$1\b")

if TYPE_CHECKING:
    from grimoire.skills import SkillRegistry


class SkillToolInput(BaseModel):
    """Input schema for the Skill tool."""

    skill: str = Field(description="The name of the skill to invoke")
    args: str | None = Field(
        default=None,
        description="Optional arguments to pass to the skill",
    )


class SkillTool(Tool):
    """Invoke a project-defined skill to inject its prompt into the conversation.

    Skills are reusable prompt templates loaded from .grimoire/skills/*.md files.
    When invoked, the skill's content is injected as a user message in the
    current conversation — unlike agents, skills run inline, not in a sub-conversation.
    """

    name = "Skill"
    description = ""  # set dynamically via configure()
    input_schema = SkillToolInput
    is_read_only = False
    is_concurrency_safe = False

    def __init__(self) -> None:
        self._skill_registry: SkillRegistry | None = None

    def configure(
        self, skill_registry: SkillRegistry, skills_desc: str | None = None
    ) -> None:
        """Late-binding configuration — called before each query loop.

        Pass skills_desc to avoid recomputing available_descriptions() if
        the caller already has it (e.g., for system prompt injection).
        """
        self._skill_registry = skill_registry

        if skills_desc is None:
            skills_desc = skill_registry.available_descriptions()
        if skills_desc:
            self.description = (
                "Invoke a project-defined skill to inject its prompt into the "
                "current conversation. Skills are reusable prompt templates.\n\n"
                "Available skills:\n"
                f"{skills_desc}\n\n"
                "Usage:\n"
                '- Use this tool with the skill name and optional arguments\n'
                '- The skill\'s prompt will be injected into the conversation\n'
                "- Follow the skill's instructions after invocation"
            )
        else:
            self.description = (
                "Invoke a project-defined skill. No skills are currently available."
            )

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        skill_name = tool_input.get("skill", "")
        return ToolSummary(name="Skill", context=skill_name)

    async def call(self, tool_input: BaseModel, context: ToolUseContext) -> ToolResult:
        if self._skill_registry is None:
            # Auto-configure with skills from cwd if not explicitly configured
            from grimoire.skills import create_skill_registry

            self.configure(create_skill_registry(context.cwd))

        assert isinstance(tool_input, SkillToolInput)

        # Normalize skill name (strip leading / if present)
        skill_name = tool_input.skill.lstrip("/").strip()

        skill_def = self._skill_registry.get(skill_name)
        if not skill_def:
            available = ", ".join(s.name for s in self._skill_registry.all())
            return ToolResult(
                content=f"Unknown skill '{skill_name}'. Available: {available or 'none'}",
                is_error=True,
            )

        # Expand prompt content with argument substitution
        expanded = _expand_prompt(skill_def.prompt_content, tool_input.args)

        return ToolResult(
            content=f"Skill '{skill_name}' activated. Follow the injected instructions.",
            metadata={
                "skill_inject": expanded,
                "skill_name": skill_name,
            },
        )


def _expand_prompt(template: str, args: str | None) -> str:
    """Substitute argument placeholders in a skill prompt.

    Supported placeholders:
    - $ARGS — replaced with the full argument string
    - $1 — alias for $ARGS (first positional argument)
    """
    replacement = args or ""
    result = _RE_ARGS.sub(replacement, template)
    result = _RE_ARG1.sub(replacement, result)
    return result
