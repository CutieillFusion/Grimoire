"""Tests for LSP diagnostics cache."""

from __future__ import annotations

import pytest

from grimoire.services.lsp_diagnostics import Diagnostic, DiagnosticsStore, uri_to_path


def _make_raw_diagnostic(
    line: int = 0,
    character: int = 0,
    severity: int = 1,
    message: str = "test error",
    source: str | None = "test",
    code: str | None = None,
) -> dict:
    """Create a raw LSP diagnostic dict."""
    d: dict = {
        "range": {
            "start": {"line": line, "character": character},
            "end": {"line": line, "character": character + 5},
        },
        "severity": severity,
        "message": message,
    }
    if source:
        d["source"] = source
    if code:
        d["code"] = code
    return d


class TestDiagnostic:
    def test_severity_label(self):
        d = Diagnostic(path="/test.py", line=0, character=0, severity=1, message="err")
        assert d.severity_label == "Error"
        d.severity = 2
        assert d.severity_label == "Warning"
        d.severity = 3
        assert d.severity_label == "Info"
        d.severity = 4
        assert d.severity_label == "Hint"

    def test_format_with_source_and_code(self):
        d = Diagnostic(
            path="/test.py",
            line=41,
            character=4,
            severity=1,
            message="Type mismatch",
            source="pyright",
            code="E001",
        )
        result = d.format()
        assert "Error (pyright)" in result
        assert "line 42:5" in result  # 1-indexed
        assert "[E001]" in result
        assert "Type mismatch" in result

    def test_format_without_source_and_code(self):
        d = Diagnostic(path="/test.py", line=0, character=0, severity=2, message="unused var")
        result = d.format()
        assert "Warning" in result
        assert "(" not in result  # no source
        assert "[" not in result  # no code


class TestDiagnosticsStore:
    def test_update_stores_diagnostics(self):
        store = DiagnosticsStore()
        store.update("file:///test.py", [_make_raw_diagnostic(message="err1")])
        diags = store.get("/test.py")
        assert len(diags) == 1
        assert diags[0].message == "err1"

    def test_update_replaces_previous(self):
        store = DiagnosticsStore()
        store.update("file:///test.py", [_make_raw_diagnostic(message="err1")])
        store.update("file:///test.py", [_make_raw_diagnostic(message="err2")])
        diags = store.get("/test.py")
        assert len(diags) == 1
        assert diags[0].message == "err2"

    def test_update_empty_clears(self):
        store = DiagnosticsStore()
        store.update("file:///test.py", [_make_raw_diagnostic()])
        store.update("file:///test.py", [])
        assert store.get("/test.py") == []

    def test_get_errors_and_warnings_filters_severity(self):
        store = DiagnosticsStore()
        store.update(
            "file:///test.py",
            [
                _make_raw_diagnostic(severity=1, message="error"),
                _make_raw_diagnostic(severity=2, message="warning"),
                _make_raw_diagnostic(severity=3, message="info"),
                _make_raw_diagnostic(severity=4, message="hint"),
            ],
        )
        filtered = store.get_errors_and_warnings("/test.py")
        assert len(filtered) == 2
        assert all(d.severity <= 2 for d in filtered)

    def test_format_for_tool_result_with_errors(self):
        store = DiagnosticsStore()
        store.update(
            "file:///test.py",
            [_make_raw_diagnostic(severity=1, message="type error", source="pyright")],
        )
        result = store.format_for_tool_result("/test.py")
        assert result is not None
        assert "--- Diagnostics ---" in result
        assert "Error (pyright)" in result
        assert "type error" in result

    def test_format_for_tool_result_no_errors_returns_none(self):
        store = DiagnosticsStore()
        store.update(
            "file:///test.py",
            [_make_raw_diagnostic(severity=3, message="info only")],
        )
        result = store.format_for_tool_result("/test.py")
        assert result is None

    def test_format_all_groups_by_file(self):
        store = DiagnosticsStore()
        store.update("file:///a.py", [_make_raw_diagnostic(message="err in a")])
        store.update("file:///b.py", [_make_raw_diagnostic(message="err in b")])
        result = store.format_all()
        assert "a.py" in result
        assert "b.py" in result
        assert "err in a" in result
        assert "err in b" in result

    def test_format_all_empty(self):
        store = DiagnosticsStore()
        result = store.format_all()
        assert "No diagnostics" in result

    def test_clear_specific_path(self):
        store = DiagnosticsStore()
        store.update("file:///a.py", [_make_raw_diagnostic()])
        store.update("file:///b.py", [_make_raw_diagnostic()])
        store.clear("/a.py")
        assert store.get("/a.py") == []
        assert len(store.get("/b.py")) == 1

    def test_clear_all(self):
        store = DiagnosticsStore()
        store.update("file:///a.py", [_make_raw_diagnostic()])
        store.clear()
        assert store.get("/a.py") == []

    def test_total_errors_and_warnings(self):
        store = DiagnosticsStore()
        store.update(
            "file:///test.py",
            [
                _make_raw_diagnostic(severity=1),
                _make_raw_diagnostic(severity=1),
                _make_raw_diagnostic(severity=2),
                _make_raw_diagnostic(severity=3),
            ],
        )
        assert store.total_errors == 2
        assert store.total_warnings == 1


class TestUriToPath:
    def test_simple_path(self):
        result = uri_to_path("file:///home/user/test.py")
        assert result == "/home/user/test.py"

    def test_encoded_spaces(self):
        result = uri_to_path("file:///home/user/my%20project/test.py")
        assert "my project" in result
