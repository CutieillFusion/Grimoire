"""GRIMOIRE.md loading — inject project-specific instructions into context."""

from __future__ import annotations

from pathlib import Path

from grimoire.constants.identity import (
    CONFIG_DIR_NAME,
    MEMORY_FILE_NAME,
    MEMORY_LOCAL_FILE_NAME,
    RULES_DIR_NAME,
)


def load_memory_files(cwd: str) -> str | None:
    """Load GRIMOIRE.md files from the config hierarchy.

    Priority (later = higher):
    1. ~/.grimoire/GRIMOIRE.md (user-global)
    2. <project>/GRIMOIRE.md or <project>/.grimoire/GRIMOIRE.md (project)
    3. <project>/.grimoire/rules/*.md (project rules)
    4. <project>/GRIMOIRE.local.md (local, gitignored)

    Traverses from CWD upward to root to find project files.
    """
    sections: list[str] = []

    # 1. User-global memory
    user_memory = Path.home() / CONFIG_DIR_NAME / MEMORY_FILE_NAME
    if user_memory.exists():
        content = user_memory.read_text().strip()
        if content:
            sections.append(f"# User Instructions ({user_memory})\n\n{content}")

    # 2-4. Walk from CWD upward to find project-level files
    current = Path(cwd).resolve()
    root = Path(current.anchor)
    project_sections: list[str] = []

    while current != root:
        # Project GRIMOIRE.md (in project root or .grimoire/)
        for candidate in [
            current / MEMORY_FILE_NAME,
            current / CONFIG_DIR_NAME / MEMORY_FILE_NAME,
        ]:
            if candidate.exists():
                content = candidate.read_text().strip()
                if content:
                    project_sections.append(f"# Project Instructions ({candidate})\n\n{content}")

        # Rules directory
        rules_dir = current / CONFIG_DIR_NAME / RULES_DIR_NAME
        if rules_dir.is_dir():
            for rule_file in sorted(rules_dir.glob("*.md")):
                content = rule_file.read_text().strip()
                if content:
                    project_sections.append(f"# Rule: {rule_file.name}\n\n{content}")

        # Local memory (gitignored)
        local_memory = current / MEMORY_LOCAL_FILE_NAME
        if local_memory.exists():
            content = local_memory.read_text().strip()
            if content:
                project_sections.append(f"# Local Instructions ({local_memory})\n\n{content}")

        # Stop at git root if found (don't traverse beyond the project)
        if (current / ".git").exists():
            break

        current = current.parent

    # Project sections are collected child-to-parent, reverse so parent comes first
    project_sections.reverse()
    sections.extend(project_sections)

    if not sections:
        return None

    return "\n\n---\n\n".join(sections)
