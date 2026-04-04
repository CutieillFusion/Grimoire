"""Shared path resolution for file tools.

Handles model hallucination of wrong root paths (e.g., /root/project/foo.py)
by trying to find the file under the actual cwd when the given path doesn't exist.
"""

from __future__ import annotations

from pathlib import Path

# Directories to ignore when globbing/grepping
IGNORE_DIRS = frozenset((".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".grimoire"))


def should_ignore_path(path: Path) -> bool:
    """Check if any component of path is in the ignore list."""
    return any(part in IGNORE_DIRS for part in path.parts)


def _safe_exists(p: Path) -> bool:
    """Check if a path exists, returning False on PermissionError."""
    try:
        return p.exists()
    except (PermissionError, OSError):
        return False


def resolve_file_path(raw_path: str, cwd: str) -> Path:
    """Resolve a file path, falling back to cwd-relative matching.

    If the path doesn't exist as given, tries progressively shorter
    suffixes under cwd. For example, if the model sends
    /root/project/tests/conftest.py but cwd is /home/user/myproj,
    this will find /home/user/myproj/tests/conftest.py.
    """
    file_path = Path(raw_path)

    # Resolve relative paths against cwd
    if not file_path.is_absolute():
        file_path = Path(cwd) / file_path

    # If it exists, we're done
    if _safe_exists(file_path):
        return file_path

    # Try resolving under cwd by stripping leading path components
    cwd_path = Path(cwd)
    parts = file_path.parts
    for i in range(1, len(parts)):
        candidate = cwd_path / Path(*parts[i:])
        if _safe_exists(candidate):
            return candidate

    # Nothing found — return the cwd-based version so errors show the right path
    return file_path
