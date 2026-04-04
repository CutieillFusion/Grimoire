"""Tests for the Skill tool."""

from __future__ import annotations

import pytest

from grimoire.core.tool import ToolUseContext
from grimoire.skills import SkillDefinition, SkillRegistry
from grimoire.tools.skill import SkillTool, SkillToolInput, _expand_prompt


class TestExpandPrompt:
    def test_args_substitution(self):
        result = _expand_prompt("Review PR $ARGS now.", "123")
        assert result == "Review PR 123 now."

    def test_dollar_one_substitution(self):
        result = _expand_prompt("Check $1 for issues.", "main.py")
        assert result == "Check main.py for issues."

    def test_both_placeholders(self):
        result = _expand_prompt("$ARGS and also $1", "hello")
        assert result == "hello and also hello"

    def test_no_args_clears_placeholder(self):
        result = _expand_prompt("Do $ARGS now.", None)
        assert result == "Do  now."

    def test_no_placeholders(self):
        result = _expand_prompt("Static prompt with no vars.", "ignored")
        assert result == "Static prompt with no vars."

    def test_args_not_in_middle_of_word(self):
        """$ARGS should only match word boundary, not $ARGSFOO."""
        result = _expand_prompt("$ARGSFOO $ARGS", "val")
        assert result == "$ARGSFOO val"


class TestSkillTool:
    @pytest.fixture()
    def registry(self) -> SkillRegistry:
        reg = SkillRegistry()
        reg.register(
            SkillDefinition(
                name="review",
                description="Code review",
                prompt_content="Review PR $ARGS with care.",
                source="project",
            )
        )
        reg.register(
            SkillDefinition(
                name="hello",
                description="Say hello",
                prompt_content="Say hello to $ARGS!",
                argument_hint="<name>",
                source="user",
            )
        )
        return reg

    @pytest.fixture()
    def tool(self, registry: SkillRegistry) -> SkillTool:
        t = SkillTool()
        t.configure(registry)
        return t

    @pytest.fixture()
    def context(self) -> ToolUseContext:
        return ToolUseContext(cwd="/tmp")

    @pytest.mark.asyncio()
    async def test_invoke_skill(self, tool: SkillTool, context: ToolUseContext):
        inp = SkillToolInput(skill="review", args="42")
        result = await tool.call(inp, context)
        assert not result.is_error
        assert result.metadata is not None
        assert result.metadata["skill_name"] == "review"
        assert result.metadata["skill_inject"] == "Review PR 42 with care."

    @pytest.mark.asyncio()
    async def test_invoke_with_leading_slash(self, tool: SkillTool, context: ToolUseContext):
        inp = SkillToolInput(skill="/hello", args="world")
        result = await tool.call(inp, context)
        assert not result.is_error
        assert result.metadata["skill_inject"] == "Say hello to world!"

    @pytest.mark.asyncio()
    async def test_unknown_skill(self, tool: SkillTool, context: ToolUseContext):
        inp = SkillToolInput(skill="nonexistent")
        result = await tool.call(inp, context)
        assert result.is_error
        assert "Unknown skill" in result.content

    @pytest.mark.asyncio()
    async def test_unconfigured_tool_auto_configures(self, context: ToolUseContext):
        tool = SkillTool()
        inp = SkillToolInput(skill="nonexistent")
        result = await tool.call(inp, context)
        # Auto-configures from cwd, then reports unknown skill (not "not configured")
        assert result.is_error
        assert "Unknown skill" in result.content

    def test_description_includes_skills(self, tool: SkillTool):
        assert "review" in tool.description
        assert "hello" in tool.description
        assert "<name>" in tool.description

    def test_empty_registry_description(self):
        tool = SkillTool()
        tool.configure(SkillRegistry())
        assert "No skills are currently available" in tool.description


class TestSkillRegistry:
    def test_available_descriptions(self):
        reg = SkillRegistry()
        reg.register(
            SkillDefinition(
                name="review",
                description="Code review",
                prompt_content="...",
                argument_hint="<pr>",
                source="project",
            )
        )
        desc = reg.available_descriptions()
        assert "review <pr>: Code review" in desc

    def test_available_descriptions_empty(self):
        reg = SkillRegistry()
        assert reg.available_descriptions() == ""
