"""Tree-sitter based source code parser for knowledge graph extraction.

Uses tree-sitter-language-pack's process() function to extract
definitions and imports from source files. Never raises on parse failure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath


@dataclass
class ParsedDefinition:
    name: str
    kind: str  # "function", "class", "method"
    parent_name: str | None
    start_line: int  # 1-indexed
    end_line: int  # 1-indexed, inclusive
    signature: str | None  # declaration line for display


@dataclass
class ParsedImport:
    module: str
    names: list[str] = field(default_factory=list)  # empty for bare "import x"
    start_line: int = 1


@dataclass
class ParseResult:
    definitions: list[ParsedDefinition] = field(default_factory=list)
    imports: list[ParsedImport] = field(default_factory=list)


# Map file extensions to tree-sitter-language-pack language names.
LANGUAGE_MAP: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".jsx": "javascript",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".rb": "ruby",
    ".c": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "c_sharp",
    ".swift": "swift",
    ".kt": "kotlin",
    ".lua": "lua",
    ".sh": "bash",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".md": "markdown",
}

# Languages we have attempted to download this session.
_downloaded: set[str] = set()


def detect_language(file_path: str) -> str | None:
    """Map file extension to tree-sitter language name. Returns None if unsupported."""
    ext = PurePosixPath(file_path).suffix.lower()
    return LANGUAGE_MAP.get(ext)


def _ensure_downloaded(language: str) -> None:
    """Download the grammar for a language if not already present."""
    if language in _downloaded:
        return
    try:
        from tree_sitter_language_pack import download, has_language

        if not has_language(language):
            download([language])
    except Exception:
        pass
    _downloaded.add(language)


def parse_file(source: bytes, language: str) -> ParseResult:
    """Parse source code and extract definitions + imports.

    Returns empty ParseResult on any failure — never raises.
    """
    try:
        return _parse_file_inner(source, language)
    except Exception:
        return ParseResult()


def _parse_file_inner(source: bytes, language: str) -> ParseResult:
    """Internal parsing logic. May raise."""
    from tree_sitter_language_pack import ProcessConfig, process

    _ensure_downloaded(language)

    text = source.decode("utf-8", errors="replace")
    result = process(text, ProcessConfig(language=language))

    source_lines = text.splitlines()

    definitions = _extract_definitions(result.get("structure", []), source_lines, parent_name=None)
    imports = _extract_imports(result.get("imports", []))

    return ParseResult(definitions=definitions, imports=imports)


def _extract_definitions(
    structure: list[dict],
    source_lines: list[str],
    parent_name: str | None,
) -> list[ParsedDefinition]:
    """Recursively extract definitions from the structure tree.

    Children of a Class node get kind="method" and parent_name set.
    """
    defs: list[ParsedDefinition] = []

    for item in structure:
        raw_kind = item.get("kind", "")
        name = item.get("name", "")
        if not name:
            continue

        span = item.get("span", {})
        start_line = span.get("start_line", 0) + 1  # convert 0-indexed → 1-indexed
        end_line = span.get("end_line", 0) + 1

        # Determine kind: if parent is a class, this is a method
        if raw_kind.lower() in ("function", "method") and parent_name is not None:
            kind = "method"
        elif raw_kind.lower() == "class":
            kind = "class"
        else:
            kind = raw_kind.lower() if raw_kind else "function"

        # Get the signature (first line of the definition)
        sig = None
        if source_lines and 0 < start_line <= len(source_lines):
            sig = source_lines[start_line - 1].strip()

        defs.append(ParsedDefinition(
            name=name,
            kind=kind,
            parent_name=parent_name,
            start_line=start_line,
            end_line=end_line,
            signature=sig,
        ))

        # Recurse into children
        children = item.get("children", [])
        if children:
            child_parent = name if kind == "class" else parent_name
            defs.extend(_extract_definitions(children, source_lines, parent_name=child_parent))

    return defs


# Regex patterns for parsing import source strings.
_RE_FROM_IMPORT = re.compile(r"from\s+([\w.]+)\s+import\s+(.+)")
_RE_IMPORT = re.compile(r"import\s+([\w.]+)")


def _extract_imports(raw_imports: list[dict]) -> list[ParsedImport]:
    """Extract imports from tree-sitter-language-pack import data."""
    imports: list[ParsedImport] = []

    for item in raw_imports:
        source_str = item.get("source", "")
        span = item.get("span", {})
        start_line = span.get("start_line", 0) + 1

        # Try "from X import Y, Z" pattern
        m = _RE_FROM_IMPORT.match(source_str.strip())
        if m:
            module = m.group(1)
            names_str = m.group(2).strip()
            names = [n.strip().split(" as ")[0].strip() for n in names_str.split(",") if n.strip()]
            imports.append(ParsedImport(module=module, names=names, start_line=start_line))
            continue

        # Try "import X" pattern
        m = _RE_IMPORT.match(source_str.strip())
        if m:
            module = m.group(1)
            imports.append(ParsedImport(module=module, names=[], start_line=start_line))
            continue

        # Fallback: store the raw source as the module name
        if source_str.strip():
            imports.append(ParsedImport(module=source_str.strip(), names=[], start_line=start_line))

    return imports
