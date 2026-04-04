"""Knowledge graph SQLite storage layer.

Handles all database operations for the local knowledge graph.
No tree-sitter dependency — pure SQLite via stdlib sqlite3.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

_SCHEMA_SQL = """\
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS files (
    path        TEXT PRIMARY KEY,
    sha256      TEXT NOT NULL,
    language    TEXT,
    indexed_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS nodes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path   TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    parent_name TEXT,
    start_line  INTEGER NOT NULL,
    end_line    INTEGER NOT NULL,
    signature   TEXT
);

CREATE INDEX IF NOT EXISTS idx_nodes_name ON nodes(name);
CREATE INDEX IF NOT EXISTS idx_nodes_file ON nodes(file_path);
CREATE INDEX IF NOT EXISTS idx_nodes_kind ON nodes(kind);

CREATE TABLE IF NOT EXISTS imports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path   TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
    module      TEXT NOT NULL,
    names       TEXT,
    start_line  INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_imports_file ON imports(file_path);
CREATE INDEX IF NOT EXISTS idx_imports_module ON imports(module);
"""


@dataclass
class NodeRow:
    id: int
    file_path: str
    name: str
    kind: str
    parent_name: str | None
    start_line: int
    end_line: int
    signature: str | None


@dataclass
class ImportRow:
    id: int
    file_path: str
    module: str
    names: str | None
    start_line: int


@dataclass
class FileRow:
    path: str
    sha256: str
    language: str | None


def _db_path(project_root: Path) -> Path:
    return project_root / ".grimoire" / "index.db"


def db_exists(project_root: Path) -> bool:
    """Check if the index database exists without creating it."""
    return _db_path(project_root).is_file()


@contextmanager
def open_db(project_root: Path) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for the full SQLite lifecycle.

    Creates .grimoire/ dir and index.db if needed. Sets WAL mode,
    foreign keys, and busy_timeout. Always closes the connection.
    """
    path = _db_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(_SCHEMA_SQL)
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# File operations
# ---------------------------------------------------------------------------


def get_file_hashes(conn: sqlite3.Connection) -> dict[str, str]:
    """Return {relative_path: sha256} for all indexed files."""
    rows = conn.execute("SELECT path, sha256 FROM files").fetchall()
    return {row["path"]: row["sha256"] for row in rows}


def upsert_file(conn: sqlite3.Connection, path: str, sha256: str, language: str | None) -> None:
    """Insert or replace a file row. CASCADE deletes clear old nodes/imports."""
    with conn:
        conn.execute("DELETE FROM files WHERE path = ?", (path,))
        conn.execute(
            "INSERT INTO files (path, sha256, language) VALUES (?, ?, ?)",
            (path, sha256, language),
        )


def delete_file(conn: sqlite3.Connection, path: str) -> None:
    """Remove a file and all its nodes/imports via CASCADE."""
    with conn:
        conn.execute("DELETE FROM files WHERE path = ?", (path,))


# ---------------------------------------------------------------------------
# Node operations
# ---------------------------------------------------------------------------


def insert_nodes(
    conn: sqlite3.Connection,
    file_path: str,
    nodes: list[dict],
) -> list[int]:
    """Bulk insert nodes for a file. Returns list of new row IDs.

    Each dict in nodes must have: name, kind, start_line, end_line.
    Optional: parent_name, signature.
    """
    ids = []
    with conn:
        for node in nodes:
            cursor = conn.execute(
                """INSERT INTO nodes (file_path, name, kind, parent_name, start_line, end_line, signature)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    file_path,
                    node["name"],
                    node["kind"],
                    node.get("parent_name"),
                    node["start_line"],
                    node["end_line"],
                    node.get("signature"),
                ),
            )
            ids.append(cursor.lastrowid)
    return ids


def search_nodes(
    conn: sqlite3.Connection,
    name_pattern: str | None = None,
    kind: str | None = None,
    file_pattern: str | None = None,
    limit: int = 50,
) -> list[NodeRow]:
    """Search nodes by name (LIKE), kind, and/or file path (LIKE)."""
    clauses = []
    params: list[str | int] = []

    if name_pattern:
        clauses.append("name LIKE ?")
        params.append(f"%{name_pattern}%")
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    if file_pattern:
        clauses.append("file_path LIKE ?")
        params.append(f"%{file_pattern}%")

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)

    rows = conn.execute(
        f"SELECT id, file_path, name, kind, parent_name, start_line, end_line, signature "
        f"FROM nodes {where} ORDER BY file_path, start_line LIMIT ?",
        params,
    ).fetchall()

    return [
        NodeRow(
            id=r["id"],
            file_path=r["file_path"],
            name=r["name"],
            kind=r["kind"],
            parent_name=r["parent_name"],
            start_line=r["start_line"],
            end_line=r["end_line"],
            signature=r["signature"],
        )
        for r in rows
    ]


def get_node_by_id(conn: sqlite3.Connection, node_id: int) -> NodeRow | None:
    """Fetch a single node by its integer ID."""
    r = conn.execute(
        "SELECT id, file_path, name, kind, parent_name, start_line, end_line, signature "
        "FROM nodes WHERE id = ?",
        (node_id,),
    ).fetchone()
    if r is None:
        return None
    return NodeRow(
        id=r["id"],
        file_path=r["file_path"],
        name=r["name"],
        kind=r["kind"],
        parent_name=r["parent_name"],
        start_line=r["start_line"],
        end_line=r["end_line"],
        signature=r["signature"],
    )


def get_file_nodes(conn: sqlite3.Connection, file_path: str) -> list[NodeRow]:
    """Get all nodes in a file, ordered by start_line."""
    return search_nodes(conn, file_pattern=file_path, limit=10000)


# ---------------------------------------------------------------------------
# Import operations
# ---------------------------------------------------------------------------


def insert_imports(conn: sqlite3.Connection, file_path: str, imports: list[dict]) -> None:
    """Bulk insert imports for a file.

    Each dict must have: module, start_line. Optional: names (comma-separated str).
    """
    with conn:
        for imp in imports:
            conn.execute(
                "INSERT INTO imports (file_path, module, names, start_line) VALUES (?, ?, ?, ?)",
                (file_path, imp["module"], imp.get("names"), imp["start_line"]),
            )


def get_file_imports(conn: sqlite3.Connection, file_path: str) -> list[ImportRow]:
    """Get all imports in a file."""
    rows = conn.execute(
        "SELECT id, file_path, module, names, start_line FROM imports WHERE file_path = ? ORDER BY start_line",
        (file_path,),
    ).fetchall()
    return [
        ImportRow(
            id=r["id"],
            file_path=r["file_path"],
            module=r["module"],
            names=r["names"],
            start_line=r["start_line"],
        )
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def get_project_summary(conn: sqlite3.Connection) -> dict:
    """Return aggregate counts for the architecture overview tool."""
    total_files = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    total_nodes = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]

    # Nodes by kind
    rows = conn.execute("SELECT kind, COUNT(*) as cnt FROM nodes GROUP BY kind ORDER BY cnt DESC").fetchall()
    nodes_by_kind = {r["kind"]: r["cnt"] for r in rows}

    # Files by language
    rows = conn.execute(
        "SELECT language, COUNT(*) as cnt FROM files WHERE language IS NOT NULL GROUP BY language ORDER BY cnt DESC"
    ).fetchall()
    files_by_language = {r["language"]: r["cnt"] for r in rows}

    # Symbols per language (via join)
    rows = conn.execute(
        "SELECT f.language, COUNT(n.id) as cnt FROM files f "
        "LEFT JOIN nodes n ON n.file_path = f.path "
        "WHERE f.language IS NOT NULL "
        "GROUP BY f.language ORDER BY cnt DESC"
    ).fetchall()
    symbols_by_language = {r["language"]: r["cnt"] for r in rows}

    # Top files by symbol count
    rows = conn.execute(
        "SELECT file_path, COUNT(*) as cnt FROM nodes GROUP BY file_path ORDER BY cnt DESC LIMIT 10"
    ).fetchall()
    top_files = [(r["file_path"], r["cnt"]) for r in rows]

    return {
        "total_files": total_files,
        "total_nodes": total_nodes,
        "nodes_by_kind": nodes_by_kind,
        "files_by_language": files_by_language,
        "symbols_by_language": symbols_by_language,
        "top_files": top_files,
    }
