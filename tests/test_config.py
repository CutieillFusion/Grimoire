"""Tests for config loading."""

import json

from grimoire.config import GrimoireSettings, load_settings


def test_default_settings():
    settings = GrimoireSettings()
    assert settings.model == "claude-sonnet-4-6"
    assert settings.permission_mode == "default"
    assert settings.auto_compact is True


def test_load_settings_no_files(tmp_path):
    settings = load_settings(str(tmp_path))
    assert settings.model == "claude-sonnet-4-6"


def test_load_user_settings(tmp_path, monkeypatch):
    # Create a fake user settings file
    config_dir = tmp_path / ".grimoire"
    config_dir.mkdir()
    (config_dir / "settings.json").write_text(json.dumps({"model": "claude-opus-4-6"}))
    monkeypatch.setenv("HOME", str(tmp_path))
    settings = load_settings(str(tmp_path))
    assert settings.model == "claude-opus-4-6"


def test_settings_hierarchy(tmp_path, monkeypatch):
    # User settings
    config_dir = tmp_path / ".grimoire"
    config_dir.mkdir()
    (config_dir / "settings.json").write_text(json.dumps({"model": "user-model", "theme": "light"}))
    # Project settings override model
    proj_dir = tmp_path / "project"
    proj_dir.mkdir()
    proj_config = proj_dir / ".grimoire"
    proj_config.mkdir()
    (proj_config / "settings.json").write_text(json.dumps({"model": "project-model"}))

    monkeypatch.setenv("HOME", str(tmp_path))
    settings = load_settings(str(proj_dir))
    assert settings.model == "project-model"  # project overrides user
    assert settings.theme == "light"  # user setting preserved
