"""Tests for GRIMOIRE.md loading."""

from grimoire.utils.memory import load_memory_files


def test_load_no_memory_files(tmp_path):
    result = load_memory_files(str(tmp_path))
    assert result is None


def test_load_project_memory(tmp_path):
    (tmp_path / "GRIMOIRE.md").write_text("# Project Rules\n\nUse pytest.")
    result = load_memory_files(str(tmp_path))
    assert result is not None
    assert "Project Rules" in result
    assert "Use pytest" in result


def test_load_grimoire_subdir(tmp_path):
    grim_dir = tmp_path / ".grimoire"
    grim_dir.mkdir()
    (grim_dir / "GRIMOIRE.md").write_text("# Subdir rules")
    result = load_memory_files(str(tmp_path))
    assert result is not None
    assert "Subdir rules" in result


def test_load_local_memory(tmp_path):
    (tmp_path / "GRIMOIRE.local.md").write_text("# Local only")
    result = load_memory_files(str(tmp_path))
    assert result is not None
    assert "Local only" in result


def test_load_rules_dir(tmp_path):
    rules_dir = tmp_path / ".grimoire" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "style.md").write_text("Use black formatter")
    result = load_memory_files(str(tmp_path))
    assert result is not None
    assert "black formatter" in result
