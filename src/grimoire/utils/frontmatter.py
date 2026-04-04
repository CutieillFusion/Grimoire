"""Shared YAML frontmatter parsing for markdown files."""

from __future__ import annotations


def split_frontmatter(text: str) -> tuple[str | None, str]:
    """Split markdown text into YAML frontmatter and body.

    Returns (frontmatter, body). frontmatter is None if not present.
    """
    stripped = text.strip()
    if not stripped.startswith("---"):
        return None, text

    # Find the closing ---
    end_idx = stripped.find("---", 3)
    if end_idx == -1:
        return None, text

    frontmatter = stripped[3:end_idx].strip()
    body = stripped[end_idx + 3:]
    return frontmatter, body
