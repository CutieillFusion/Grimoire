"""Tests for the knowledge graph SQLite storage layer."""

import sqlite3

import pytest

from grimoire.services.kg_store import (
    NodeRow,
    db_exists,
    delete_file,
    get_file_hashes,
    get_file_imports,
    get_file_nodes,
    get_node_by_id,
    get_project_summary,
    insert_imports,
    insert_nodes,
    open_db,
    search_nodes,
    upsert_file,
)


# ---------------------------------------------------------------------------
# open_db lifecycle tests
# ---------------------------------------------------------------------------


def test_open_db_creates_dir_and_file(tmp_path):
    """open_db should create .grimoire/ and index.db if they don't exist."""
    with open_db(tmp_path) as conn:
        assert conn is not None
    assert (tmp_path / ".grimoire" / "index.db").is_file()


def test_open_db_idempotent(tmp_path):
    """Calling open_db twice on the same path should work without errors."""
    with open_db(tmp_path) as conn1:
        upsert_file(conn1, "a.py", "abc123", "python")
    with open_db(tmp_path) as conn2:
        hashes = get_file_hashes(conn2)
    assert hashes == {"a.py": "abc123"}


def test_open_db_sets_wal_mode(tmp_path):
    """open_db should set WAL journal mode."""
    with open_db(tmp_path) as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode == "wal"


def test_open_db_sets_foreign_keys(tmp_path):
    """open_db should enable foreign key enforcement."""
    with open_db(tmp_path) as conn:
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk == 1


def test_open_db_creates_all_tables(tmp_path):
    """open_db should create files, nodes, and imports tables."""
    with open_db(tmp_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
    assert {"files", "nodes", "imports"} <= tables


def test_open_db_closes_on_exception(tmp_path):
    """Connection should be closed even if an exception occurs inside the block."""
    conn_ref = None
    with pytest.raises(RuntimeError):
        with open_db(tmp_path) as conn:
            conn_ref = conn
            raise RuntimeError("test error")
    # After the context manager exits, the connection should be closed.
    # Attempting to use it should raise.
    with pytest.raises(sqlite3.ProgrammingError):
        conn_ref.execute("SELECT 1")


def test_db_exists_false_before_creation(tmp_path):
    """db_exists should return False before any sync."""
    assert db_exists(tmp_path) is False


def test_db_exists_true_after_creation(tmp_path):
    """db_exists should return True after open_db has been called."""
    with open_db(tmp_path):
        pass
    assert db_exists(tmp_path) is True


# ---------------------------------------------------------------------------
# File CRUD tests
# ---------------------------------------------------------------------------


def test_upsert_file_insert(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "src/main.py", "aaa111", "python")
        hashes = get_file_hashes(conn)
    assert hashes == {"src/main.py": "aaa111"}


def test_upsert_file_update_changes_hash(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "src/main.py", "old_hash", "python")
        upsert_file(conn, "src/main.py", "new_hash", "python")
        hashes = get_file_hashes(conn)
    assert hashes == {"src/main.py": "new_hash"}


def test_upsert_file_cascades_old_nodes(tmp_path):
    """Upserting a file should delete its old nodes."""
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "v1", "python")
        insert_nodes(conn, "a.py", [{"name": "foo", "kind": "function", "start_line": 1, "end_line": 5}])
        assert len(search_nodes(conn, name_pattern="foo")) == 1

        # Re-upsert the file — old nodes should be gone
        upsert_file(conn, "a.py", "v2", "python")
        assert len(search_nodes(conn, name_pattern="foo")) == 0


def test_delete_file_cascades(tmp_path):
    """Deleting a file should cascade-delete its nodes and imports."""
    with open_db(tmp_path) as conn:
        upsert_file(conn, "x.py", "hash1", "python")
        insert_nodes(conn, "x.py", [{"name": "bar", "kind": "function", "start_line": 1, "end_line": 3}])
        insert_imports(conn, "x.py", [{"module": "os", "start_line": 1}])

        delete_file(conn, "x.py")

        assert get_file_hashes(conn) == {}
        assert search_nodes(conn, name_pattern="bar") == []
        assert get_file_imports(conn, "x.py") == []


def test_get_file_hashes_multiple(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h1", "python")
        upsert_file(conn, "b.py", "h2", "python")
        upsert_file(conn, "c.js", "h3", "javascript")
        hashes = get_file_hashes(conn)
    assert len(hashes) == 3
    assert hashes["a.py"] == "h1"
    assert hashes["c.js"] == "h3"


# ---------------------------------------------------------------------------
# Node operations
# ---------------------------------------------------------------------------


def test_insert_nodes_returns_ids(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        ids = insert_nodes(
            conn,
            "a.py",
            [
                {"name": "foo", "kind": "function", "start_line": 1, "end_line": 3},
                {"name": "Bar", "kind": "class", "start_line": 5, "end_line": 20},
                {"name": "baz", "kind": "method", "parent_name": "Bar", "start_line": 6, "end_line": 10},
            ],
        )
    assert len(ids) == 3
    assert all(isinstance(i, int) for i in ids)


def test_search_nodes_by_name(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        insert_nodes(
            conn,
            "a.py",
            [
                {"name": "ToolRegistry", "kind": "class", "start_line": 1, "end_line": 10},
                {"name": "GrepTool", "kind": "class", "start_line": 11, "end_line": 20},
                {"name": "grep_search", "kind": "function", "start_line": 21, "end_line": 30},
            ],
        )
        results = search_nodes(conn, name_pattern="Tool")
    assert len(results) == 2
    names = {r.name for r in results}
    assert names == {"ToolRegistry", "GrepTool"}


def test_search_nodes_by_kind(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        insert_nodes(
            conn,
            "a.py",
            [
                {"name": "Foo", "kind": "class", "start_line": 1, "end_line": 10},
                {"name": "bar", "kind": "function", "start_line": 11, "end_line": 15},
            ],
        )
        results = search_nodes(conn, kind="class")
    assert len(results) == 1
    assert results[0].name == "Foo"


def test_search_nodes_by_file_pattern(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "tools/grep.py", "h1", "python")
        upsert_file(conn, "core/tool.py", "h2", "python")
        insert_nodes(conn, "tools/grep.py", [{"name": "GrepTool", "kind": "class", "start_line": 1, "end_line": 5}])
        insert_nodes(conn, "core/tool.py", [{"name": "Tool", "kind": "class", "start_line": 1, "end_line": 5}])

        results = search_nodes(conn, file_pattern="tools/")
    assert len(results) == 1
    assert results[0].name == "GrepTool"


def test_search_nodes_combined_filters(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "tools/a.py", "h", "python")
        insert_nodes(
            conn,
            "tools/a.py",
            [
                {"name": "FooTool", "kind": "class", "start_line": 1, "end_line": 5},
                {"name": "foo_helper", "kind": "function", "start_line": 6, "end_line": 10},
            ],
        )
        results = search_nodes(conn, name_pattern="foo", kind="class", file_pattern="tools/")
    # Only FooTool matches all three: name contains "foo", kind is class, file in tools/
    # (LIKE is case-insensitive by default for ASCII in SQLite)
    assert len(results) == 1
    assert results[0].name == "FooTool"


def test_search_nodes_limit(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "big.py", "h", "python")
        nodes = [{"name": f"func_{i}", "kind": "function", "start_line": i, "end_line": i + 1} for i in range(100)]
        insert_nodes(conn, "big.py", nodes)

        results = search_nodes(conn, limit=10)
    assert len(results) == 10


def test_search_nodes_no_filters_returns_all(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        insert_nodes(
            conn,
            "a.py",
            [
                {"name": "foo", "kind": "function", "start_line": 1, "end_line": 3},
                {"name": "bar", "kind": "function", "start_line": 4, "end_line": 6},
            ],
        )
        results = search_nodes(conn)
    assert len(results) == 2


def test_get_node_by_id(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        ids = insert_nodes(
            conn,
            "a.py",
            [{"name": "hello", "kind": "function", "start_line": 1, "end_line": 5, "signature": "def hello():"}],
        )
        node = get_node_by_id(conn, ids[0])
    assert node is not None
    assert node.name == "hello"
    assert node.signature == "def hello():"


def test_get_node_by_id_not_found(tmp_path):
    with open_db(tmp_path) as conn:
        node = get_node_by_id(conn, 99999)
    assert node is None


def test_get_file_nodes(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        upsert_file(conn, "b.py", "h2", "python")
        insert_nodes(conn, "a.py", [{"name": "foo", "kind": "function", "start_line": 1, "end_line": 3}])
        insert_nodes(conn, "b.py", [{"name": "bar", "kind": "function", "start_line": 1, "end_line": 3}])

        nodes_a = get_file_nodes(conn, "a.py")
    assert len(nodes_a) == 1
    assert nodes_a[0].name == "foo"


# ---------------------------------------------------------------------------
# Import operations
# ---------------------------------------------------------------------------


def test_insert_and_get_imports(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h", "python")
        insert_imports(
            conn,
            "a.py",
            [
                {"module": "os.path", "names": "join,exists", "start_line": 1},
                {"module": "sys", "start_line": 2},
            ],
        )
        imports = get_file_imports(conn, "a.py")
    assert len(imports) == 2
    assert imports[0].module == "os.path"
    assert imports[0].names == "join,exists"
    assert imports[1].module == "sys"
    assert imports[1].names is None


# ---------------------------------------------------------------------------
# Project summary
# ---------------------------------------------------------------------------


def test_get_project_summary(tmp_path):
    with open_db(tmp_path) as conn:
        upsert_file(conn, "a.py", "h1", "python")
        upsert_file(conn, "b.py", "h2", "python")
        upsert_file(conn, "c.js", "h3", "javascript")

        insert_nodes(
            conn,
            "a.py",
            [
                {"name": "Foo", "kind": "class", "start_line": 1, "end_line": 10},
                {"name": "bar", "kind": "function", "start_line": 11, "end_line": 15},
            ],
        )
        insert_nodes(
            conn,
            "b.py",
            [{"name": "baz", "kind": "function", "start_line": 1, "end_line": 5}],
        )

        summary = get_project_summary(conn)

    assert summary["total_files"] == 3
    assert summary["total_nodes"] == 3
    assert summary["nodes_by_kind"]["function"] == 2
    assert summary["nodes_by_kind"]["class"] == 1
    assert summary["files_by_language"]["python"] == 2
    assert summary["files_by_language"]["javascript"] == 1
    assert len(summary["top_files"]) == 2  # only 2 files have nodes
    assert summary["top_files"][0] == ("a.py", 2)  # a.py has most symbols


def test_get_project_summary_empty(tmp_path):
    with open_db(tmp_path) as conn:
        summary = get_project_summary(conn)
    assert summary["total_files"] == 0
    assert summary["total_nodes"] == 0
    assert summary["nodes_by_kind"] == {}
    assert summary["top_files"] == []
