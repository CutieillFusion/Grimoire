"""Tests for skill loading from .md files."""

from __future__ import annotations

from pathlib import Path

import pytest

from grimoire.skills import SkillDefinition, SkillRegistry
from grimoire.skills.loader import _parse_skill_file, load_skills
from grimoire.utils.frontmatter import split_frontmatter


class TestSplitFrontmatter:
    def test_valid_frontmatter(self):
        text = "---\nname: test\n---\nBody content"
        fm, body = split_frontmatter(text)
        assert fm == "name: test"
        assert "Body content" in body

    def test_no_frontmatter(self):
        text = "Just regular markdown"
        fm, body = split_frontmatter(text)
        assert fm is None
        assert body == text

    def test_missing_closing_fence(self):
        text = "---\nname: test\nBody content"
        fm, body = split_frontmatter(text)
        assert fm is None

    def test_empty_frontmatter(self):
        text = "---\n---\nBody"
        fm, body = split_frontmatter(text)
        assert fm == ""


class TestParseSkillFile:
    def test_valid_skill(self, tmp_path: Path):
        skill_file = tmp_path / "review.md"
        skill_file.write_text(
            "---\n"
            "name: review\n"
            "description: Review code changes\n"
            "argument-hint: '<pr-number>'\n"
            "---\n\n"
            "Review PR $ARGS thoroughly.\n"
        )
        skill = _parse_skill_file(skill_file, source="project")
        assert skill is not None
        assert skill.name == "review"
        assert skill.description == "Review code changes"
        assert skill.argument_hint == "<pr-number>"
        assert "Review PR $ARGS" in skill.prompt_content
        assert skill.source == "project"

    def test_missing_name(self, tmp_path: Path):
        skill_file = tmp_path / "bad.md"
        skill_file.write_text(
            "---\n"
            "description: No name\n"
            "---\n\n"
            "Prompt content.\n"
        )
        assert _parse_skill_file(skill_file, source="user") is None

    def test_missing_description(self, tmp_path: Path):
        skill_file = tmp_path / "bad.md"
        skill_file.write_text(
            "---\n"
            "name: bad\n"
            "---\n\n"
            "Prompt content.\n"
        )
        assert _parse_skill_file(skill_file, source="user") is None

    def test_empty_body(self, tmp_path: Path):
        skill_file = tmp_path / "empty.md"
        skill_file.write_text(
            "---\n"
            "name: empty\n"
            "description: Has no body\n"
            "---\n"
        )
        assert _parse_skill_file(skill_file, source="user") is None

    def test_allowed_tools_string(self, tmp_path: Path):
        skill_file = tmp_path / "tool.md"
        skill_file.write_text(
            "---\n"
            "name: tool-test\n"
            "description: Test\n"
            "allowed-tools: Bash\n"
            "---\n\n"
            "Do something.\n"
        )
        skill = _parse_skill_file(skill_file, source="project")
        assert skill is not None
        assert skill.allowed_tools == ["Bash"]

    def test_allowed_tools_list(self, tmp_path: Path):
        skill_file = tmp_path / "tools.md"
        skill_file.write_text(
            "---\n"
            "name: multi-tool\n"
            "description: Test\n"
            "allowed-tools:\n"
            "  - Bash\n"
            "  - Read\n"
            "---\n\n"
            "Do something.\n"
        )
        skill = _parse_skill_file(skill_file, source="project")
        assert skill is not None
        assert skill.allowed_tools == ["Bash", "Read"]

    def test_model_override(self, tmp_path: Path):
        skill_file = tmp_path / "model.md"
        skill_file.write_text(
            "---\n"
            "name: fast-skill\n"
            "description: Uses haiku\n"
            "model: haiku\n"
            "---\n\n"
            "Quick task.\n"
        )
        skill = _parse_skill_file(skill_file, source="project")
        assert skill is not None
        assert skill.model == "haiku"


class TestLoadSkills:
    def test_project_overrides_user(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        # Set up user skills dir
        user_dir = tmp_path / "user" / ".grimoire" / "skills"
        user_dir.mkdir(parents=True)
        (user_dir / "shared.md").write_text(
            "---\nname: shared\ndescription: User version\n---\nUser prompt."
        )

        # Set up project skills dir
        project_dir = tmp_path / "project" / ".grimoire" / "skills"
        project_dir.mkdir(parents=True)
        (project_dir / "shared.md").write_text(
            "---\nname: shared\ndescription: Project version\n---\nProject prompt."
        )

        monkeypatch.setattr(Path, "home", lambda: tmp_path / "user")

        registry = SkillRegistry()
        load_skills(registry, str(tmp_path / "project"))

        skill = registry.get("shared")
        assert skill is not None
        assert skill.description == "Project version"
        assert skill.source == "project"

    def test_no_skills_dir(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "nonexistent")
        registry = SkillRegistry()
        load_skills(registry, str(tmp_path / "also-nonexistent"))
        assert len(registry) == 0
