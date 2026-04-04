"""Knowledge graph indexer — discovers, hashes, parses, and stores source symbols.

Orchestrates file discovery, SHA-256 hashing, tree-sitter parsing,
and SQLite storage for incremental codebase indexing.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from grimoire.services.kg_parser import LANGUAGE_MAP, detect_language, parse_file
from grimoire.services.kg_store import (
    delete_file,
    get_file_hashes,
    insert_imports,
    insert_nodes,
    open_db,
    upsert_file,
)
from grimoire.tools._path import IGNORE_DIRS

# Directories to skip during indexing (IGNORE_DIRS + .grimoire)
_INDEX_IGNORE = IGNORE_DIRS | frozenset((".grimoire",))

# Extensions we index (keys of LANGUAGE_MAP)
_INDEXABLE_EXTENSIONS = frozenset(LANGUAGE_MAP.keys())


@dataclass
class SyncResult:
    files_added: int = 0
    files_updated: int = 0
    files_removed: int = 0
    total_nodes: int = 0
    errors: list[str] = field(default_factory=list)


def discover_files(project_root: Path) -> list[Path]:
    """Walk project_root recursively, returning files with recognized extensions.

    Skips directories in IGNORE_DIRS and .grimoire.
    Returns absolute paths sorted alphabetically.
    """
    results: list[Path] = []

    def _walk(directory: Path) -> None:
        try:
            entries = sorted(directory.iterdir())
        except (PermissionError, OSError):
            return
        for entry in entries:
            if entry.is_dir():
                if entry.name not in _INDEX_IGNORE:
                    _walk(entry)
            elif entry.is_file():
                if entry.suffix.lower() in _INDEXABLE_EXTENSIONS:
                    results.append(entry)

    _walk(project_root)
    return results


def hash_file(file_path: Path) -> str:
    """Return SHA-256 hex digest of file contents. Reads in 8KB chunks."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(8192)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def compute_file_hashes(files: list[Path], project_root: Path) -> dict[str, str]:
    """Return {relative_posix_path: sha256} for a list of absolute paths."""
    result: dict[str, str] = {}
    for f in files:
        try:
            rel = str(PurePosixPath(f.relative_to(project_root)))
            result[rel] = hash_file(f)
        except (PermissionError, OSError, ValueError):
            continue
    return result


def diff_hashes(
    current: dict[str, str],
    stored: dict[str, str],
) -> tuple[list[str], list[str], list[str]]:
    """Compare current vs stored file hashes.

    Returns (added, changed, removed) — three lists of relative paths.
    """
    current_keys = set(current.keys())
    stored_keys = set(stored.keys())

    added = sorted(current_keys - stored_keys)
    removed = sorted(stored_keys - current_keys)
    changed = sorted(k for k in current_keys & stored_keys if current[k] != stored[k])

    return added, changed, removed


def sync_project(project_root: Path) -> SyncResult:
    """Full incremental sync pipeline.

    1. Opens DB via open_db (creates if needed, auto-closes)
    2. Discovers files + computes hashes
    3. Diffs against stored hashes
    4. Deletes removed files (CASCADE)
    5. For added/changed: parse + store
    6. Returns summary
    """
    result = SyncResult()

    with open_db(project_root) as conn:
        # Discover and hash current files
        files = discover_files(project_root)
        current_hashes = compute_file_hashes(files, project_root)

        # Diff against stored state
        stored_hashes = get_file_hashes(conn)
        added, changed, removed = diff_hashes(current_hashes, stored_hashes)

        result.files_added = len(added)
        result.files_updated = len(changed)
        result.files_removed = len(removed)

        # Remove deleted files
        for rel_path in removed:
            delete_file(conn, rel_path)

        # Index new and changed files
        for rel_path in added + changed:
            abs_path = project_root / rel_path
            language = detect_language(rel_path)

            try:
                source = abs_path.read_bytes()
            except (PermissionError, OSError) as e:
                result.errors.append(f"{rel_path}: {e}")
                continue

            # Store file entry (CASCADE deletes old nodes/imports for changed files)
            upsert_file(conn, rel_path, current_hashes[rel_path], language)

            # Parse if we have a language (some files like .json may not produce symbols)
            if language:
                parsed = parse_file(source, language)

                if parsed.definitions:
                    node_dicts = [
                        {
                            "name": d.name,
                            "kind": d.kind,
                            "parent_name": d.parent_name,
                            "start_line": d.start_line,
                            "end_line": d.end_line,
                            "signature": d.signature,
                        }
                        for d in parsed.definitions
                    ]
                    ids = insert_nodes(conn, rel_path, node_dicts)
                    result.total_nodes += len(ids)

                if parsed.imports:
                    import_dicts = [
                        {
                            "module": imp.module,
                            "names": ",".join(imp.names) if imp.names else None,
                            "start_line": imp.start_line,
                        }
                        for imp in parsed.imports
                    ]
                    insert_imports(conn, rel_path, import_dicts)

    return result
