"""Tests for plan file management."""

from pathlib import Path

from grimoire.utils.plans import (
    clear_plan_cache,
    generate_slug,
    get_plan,
    get_plan_file_path,
    get_plan_slug,
    is_plan_file,
)


def test_generate_slug_format():
    slug = generate_slug()
    parts = slug.split("-")
    assert len(parts) == 3, f"Slug should be adjective-verb-noun, got: {slug}"


def test_generate_slug_randomness():
    slugs = {generate_slug() for _ in range(20)}
    assert len(slugs) > 5, "Slugs should have variety"


def test_get_plan_slug_cached():
    clear_plan_cache()
    slug1 = get_plan_slug("test-session-123")
    slug2 = get_plan_slug("test-session-123")
    assert slug1 == slug2  # Same session = same slug
    clear_plan_cache()


def test_get_plan_file_path():
    clear_plan_cache()
    path = get_plan_file_path("test-session-456")
    assert path.endswith(".md")
    assert "plans" in path
    clear_plan_cache()


def test_get_plan_nonexistent():
    clear_plan_cache()
    plan = get_plan("nonexistent-session")
    assert plan is None
    clear_plan_cache()


def test_get_plan_existing(tmp_path, monkeypatch):
    clear_plan_cache()
    # Write a plan file directly
    path = get_plan_file_path("write-test")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("# My Plan\n\nDo stuff.")
    plan = get_plan("write-test")
    assert plan == "# My Plan\n\nDo stuff."
    # Cleanup
    Path(path).unlink(missing_ok=True)
    clear_plan_cache()


def test_is_plan_file_match():
    clear_plan_cache()
    path = get_plan_file_path("match-test")
    assert is_plan_file(path, "match-test")
    clear_plan_cache()


def test_is_plan_file_no_match():
    clear_plan_cache()
    get_plan_file_path("match-test-2")
    assert not is_plan_file("/some/other/file.md", "match-test-2")
    clear_plan_cache()
