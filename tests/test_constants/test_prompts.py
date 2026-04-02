"""Tests for system prompt construction."""

from grimoire.constants.prompts import (
    EnvironmentInfo,
    build_system_prompt,
    get_plan_mode_instructions,
)


def test_build_system_prompt_contains_identity():
    env = EnvironmentInfo(
        cwd="/tmp",
        platform_name="linux",
        shell="bash",
        os_version="Linux",
        model="claude-sonnet-4-6",
    )
    prompt = build_system_prompt(env)
    full = "\n".join(prompt)
    assert "Grimoire" in full
    assert "coding" in full.lower()


def test_build_system_prompt_contains_environment():
    env = EnvironmentInfo(
        cwd="/home/user/project",
        platform_name="linux",
        shell="zsh",
        os_version="Linux 6.x",
        model="claude-haiku-4-5-20251001",
    )
    prompt = build_system_prompt(env)
    full = "\n".join(prompt)
    assert "/home/user/project" in full
    assert "zsh" in full


def test_get_plan_mode_instructions_no_plan():
    text = get_plan_mode_instructions("/tmp/plan.md", plan_exists=False)
    assert "Plan mode is active" in text
    assert "No plan file exists yet" in text
    assert "/tmp/plan.md" in text


def test_get_plan_mode_instructions_existing_plan():
    text = get_plan_mode_instructions("/tmp/plan.md", plan_exists=True)
    assert "already exists" in text
    assert "Edit tool" in text
