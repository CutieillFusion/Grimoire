"""LSP diagnostics cache — stores and formats diagnostics from all language servers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

SEVERITY_MAP = {1: "Error", 2: "Warning", 3: "Info", 4: "Hint"}


def uri_to_path(uri: str) -> str:
    """Convert a file:// URI to an absolute file path."""
    parsed = urlparse(uri)
    return str(Path(unquote(parsed.path)).resolve())


@dataclass
class Diagnostic:
    """A single diagnostic (error/warning) from an LSP server."""

    path: str
    line: int  # 0-based from LSP
    character: int  # 0-based from LSP
    severity: int  # 1=Error, 2=Warning, 3=Info, 4=Hint
    message: str
    source: str | None = None
    code: str | None = None

    @property
    def severity_label(self) -> str:
        return SEVERITY_MAP.get(self.severity, "Unknown")

    def format(self) -> str:
        """Format for display in tool results.

        Example: Error (pyright) line 42:5 [E0001]: Cannot assign type 'str' to 'int'
        """
        src = f" ({self.source})" if self.source else ""
        code_str = f" [{self.code}]" if self.code else ""
        return f"{self.severity_label}{src} line {self.line + 1}:{self.character + 1}{code_str}: {self.message}"


class DiagnosticsStore:
    """Cache of diagnostics from all LSP servers, keyed by resolved file path."""

    def __init__(self) -> None:
        self._store: dict[str, list[Diagnostic]] = {}

    def update(self, uri: str, diagnostics_raw: list[dict]) -> None:
        """Replace all diagnostics for a URI with new ones."""
        path = uri_to_path(uri)
        if not diagnostics_raw:
            self._store.pop(path, None)
            return

        diags = []
        for raw in diagnostics_raw:
            rng = raw.get("range", {}).get("start", {})
            code = raw.get("code")
            diags.append(
                Diagnostic(
                    path=path,
                    line=rng.get("line", 0),
                    character=rng.get("character", 0),
                    severity=raw.get("severity", 1),
                    message=raw.get("message", ""),
                    source=raw.get("source"),
                    code=str(code) if code is not None else None,
                )
            )
        self._store[path] = diags

    def get(self, path: str) -> list[Diagnostic]:
        """Get diagnostics for a specific file path."""
        return self._store.get(str(Path(path).resolve()), [])

    def get_errors_and_warnings(self, path: str) -> list[Diagnostic]:
        """Get only Error (1) and Warning (2) severity diagnostics."""
        return [d for d in self.get(path) if d.severity <= 2]

    def format_for_tool_result(self, path: str) -> str | None:
        """Format diagnostics for appending to a tool result.

        Returns None if no errors/warnings.
        """
        diags = self.get_errors_and_warnings(path)
        if not diags:
            return None
        lines = ["\n\n--- Diagnostics ---"]
        for d in sorted(diags, key=lambda x: (x.severity, x.line)):
            lines.append(d.format())
        return "\n".join(lines)

    def format_all(self, cwd: str | None = None) -> str:
        """Format all diagnostics across all files.

        Groups by file, shows relative paths if cwd provided.
        """
        if not self._store:
            return "No diagnostics."

        sections = []
        for path in sorted(self._store):
            diags = [d for d in self._store[path] if d.severity <= 2]
            if not diags:
                continue

            display_path = path
            if cwd:
                try:
                    display_path = str(Path(path).relative_to(cwd))
                except ValueError:
                    pass

            lines = [f"\n{display_path}:"]
            for d in sorted(diags, key=lambda x: (x.severity, x.line)):
                lines.append(f"  {d.format()}")
            sections.append("\n".join(lines))

        return "\n".join(sections) if sections else "No errors or warnings."

    def clear(self, path: str | None = None) -> None:
        """Clear diagnostics for a path, or all if path is None."""
        if path is None:
            self._store.clear()
        else:
            self._store.pop(str(Path(path).resolve()), None)

    @property
    def total_errors(self) -> int:
        return sum(1 for diags in self._store.values() for d in diags if d.severity == 1)

    @property
    def total_warnings(self) -> int:
        return sum(1 for diags in self._store.values() for d in diags if d.severity == 2)
