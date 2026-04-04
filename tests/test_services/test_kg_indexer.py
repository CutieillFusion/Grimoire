"""Tests for the knowledge graph indexer orchestrator."""

import hashlib

import pytest

from grimoire.services.kg_indexer import (
    compute_file_hashes,
    diff_hashes,
    discover_files,
    hash_file,
    sync_project,
)
from grimoire.services.kg_store import get_file_hashes, open_db, search_nodes


# ---------------------------------------------------------------------------
# File discovery
# ---------------------------------------------------------------------------


def test_discover_files_finds_python(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("pass")
    (tmp_path / "src" / "b.py").write_text("pass")
    (tmp_path / "README.md").write_text("# hi")

    files = discover_files(tmp_path)
    names = {f.name for f in files}
    assert "a.py" in names
    assert "b.py" in names
    assert "README.md" in names  # .md is in LANGUAGE_MAP


def test_discover_files_ignores_dirs(tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("var x;")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "y.js").write_text("var y;")

    files = discover_files(tmp_path)
    names = {f.name for f in files}
    assert "y.js" in names
    assert "x.js" not in names


def test_discover_files_ignores_grimoire_dir(tmp_path):
    grim = tmp_path / ".grimoire"
    grim.mkdir()
    (grim / "index.db").write_bytes(b"fake db")

    files = discover_files(tmp_path)
    paths = {str(f) for f in files}
    assert not any(".grimoire" in p for p in paths)


def test_discover_files_skips_unknown_extensions(tmp_path):
    (tmp_path / "data.xyz").write_text("stuff")
    (tmp_path / "app.py").write_text("pass")

    files = discover_files(tmp_path)
    names = {f.name for f in files}
    assert "app.py" in names
    assert "data.xyz" not in names


def test_discover_files_empty_dir(tmp_path):
    files = discover_files(tmp_path)
    assert files == []


# ---------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------


def test_hash_file_deterministic(tmp_path):
    f = tmp_path / "test.py"
    content = b"hello world"
    f.write_bytes(content)

    expected = hashlib.sha256(content).hexdigest()
    assert hash_file(f) == expected


def test_hash_file_changes_with_content(tmp_path):
    f = tmp_path / "test.py"
    f.write_bytes(b"version 1")
    h1 = hash_file(f)

    f.write_bytes(b"version 2")
    h2 = hash_file(f)

    assert h1 != h2


def test_compute_file_hashes_relative_paths(tmp_path):
    (tmp_path / "src").mkdir()
    f = tmp_path / "src" / "main.py"
    f.write_text("pass")

    hashes = compute_file_hashes([f], tmp_path)
    assert "src/main.py" in hashes
    # No absolute paths
    assert not any(k.startswith("/") for k in hashes)


# ---------------------------------------------------------------------------
# Diff hashes (pure function)
# ---------------------------------------------------------------------------


def test_diff_hashes_all_new():
    added, changed, removed = diff_hashes({"a.py": "abc"}, {})
    assert added == ["a.py"]
    assert changed == []
    assert removed == []


def test_diff_hashes_one_changed():
    added, changed, removed = diff_hashes({"a.py": "new"}, {"a.py": "old"})
    assert added == []
    assert changed == ["a.py"]
    assert removed == []


def test_diff_hashes_one_removed():
    added, changed, removed = diff_hashes({}, {"a.py": "abc"})
    assert added == []
    assert changed == []
    assert removed == ["a.py"]


def test_diff_hashes_mixed():
    current = {"a.py": "same", "b.py": "changed", "d.py": "new"}
    stored = {"a.py": "same", "b.py": "old", "c.py": "deleted"}

    added, changed, removed = diff_hashes(current, stored)
    assert added == ["d.py"]
    assert changed == ["b.py"]
    assert removed == ["c.py"]


def test_diff_hashes_no_changes():
    hashes = {"a.py": "h1", "b.py": "h2"}
    added, changed, removed = diff_hashes(hashes, hashes)
    assert added == []
    assert changed == []
    assert removed == []


# ---------------------------------------------------------------------------
# Full sync pipeline
# ---------------------------------------------------------------------------


def test_sync_project_fresh(tmp_path):
    (tmp_path / "a.py").write_text("def foo():\n    pass\n")
    (tmp_path / "b.py").write_text("class Bar:\n    def baz(self):\n        pass\n")

    result = sync_project(tmp_path)

    assert result.files_added == 2
    assert result.files_updated == 0
    assert result.files_removed == 0
    assert result.total_nodes >= 3  # foo, Bar, baz
    assert result.errors == []

    # Verify DB state
    with open_db(tmp_path) as conn:
        hashes = get_file_hashes(conn)
        assert len(hashes) == 2
        nodes = search_nodes(conn)
        assert len(nodes) >= 3


def test_sync_project_incremental(tmp_path):
    (tmp_path / "a.py").write_text("def original():\n    pass\n")
    (tmp_path / "b.py").write_text("def to_delete():\n    pass\n")

    # First sync
    r1 = sync_project(tmp_path)
    assert r1.files_added == 2

    # Modify a, delete b, add c
    (tmp_path / "a.py").write_text("def modified():\n    pass\n")
    (tmp_path / "b.py").unlink()
    (tmp_path / "c.py").write_text("def new_func():\n    pass\n")

    # Second sync
    r2 = sync_project(tmp_path)
    assert r2.files_added == 1  # c.py
    assert r2.files_updated == 1  # a.py
    assert r2.files_removed == 1  # b.py

    # Verify DB has correct state
    with open_db(tmp_path) as conn:
        hashes = get_file_hashes(conn)
        assert set(hashes.keys()) == {"a.py", "c.py"}

        nodes = search_nodes(conn)
        names = {n.name for n in nodes}
        assert "modified" in names
        assert "new_func" in names
        assert "original" not in names
        assert "to_delete" not in names


def test_sync_project_no_changes(tmp_path):
    (tmp_path / "a.py").write_text("def stable():\n    pass\n")

    sync_project(tmp_path)
    r2 = sync_project(tmp_path)

    assert r2.files_added == 0
    assert r2.files_updated == 0
    assert r2.files_removed == 0


def test_sync_project_creates_grimoire_dir(tmp_path):
    (tmp_path / "x.py").write_text("pass")

    assert not (tmp_path / ".grimoire").exists()
    sync_project(tmp_path)
    assert (tmp_path / ".grimoire" / "index.db").is_file()


def test_sync_project_empty_dir(tmp_path):
    result = sync_project(tmp_path)
    assert result.files_added == 0
    assert result.total_nodes == 0
