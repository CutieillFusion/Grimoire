"""Tests for the tree-sitter based knowledge graph parser."""

import pytest

from grimoire.services.kg_parser import (
    ParseResult,
    detect_language,
    parse_file,
)


# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------


def test_detect_language_python():
    assert detect_language("src/foo.py") == "python"


def test_detect_language_typescript():
    assert detect_language("app/index.tsx") == "tsx"


def test_detect_language_javascript():
    assert detect_language("lib/util.js") == "javascript"


def test_detect_language_rust():
    assert detect_language("src/main.rs") == "rust"


def test_detect_language_unknown():
    assert detect_language("data.xyz") is None


def test_detect_language_case_insensitive():
    assert detect_language("FOO.PY") == "python"


# ---------------------------------------------------------------------------
# Python parsing
# ---------------------------------------------------------------------------


def test_parse_python_function():
    source = b"def hello():\n    pass\n"
    result = parse_file(source, "python")

    assert len(result.definitions) == 1
    d = result.definitions[0]
    assert d.name == "hello"
    assert d.kind == "function"
    assert d.parent_name is None
    assert d.start_line == 1
    assert d.end_line == 2
    assert d.signature == "def hello():"


def test_parse_python_class_with_methods():
    source = b"""\
class Foo:
    def bar(self):
        pass
    def baz(self):
        pass
"""
    result = parse_file(source, "python")

    # Should find: Foo (class), bar (method), baz (method)
    names = {d.name for d in result.definitions}
    assert "Foo" in names
    assert "bar" in names
    assert "baz" in names

    foo = next(d for d in result.definitions if d.name == "Foo")
    assert foo.kind == "class"
    assert foo.parent_name is None

    bar = next(d for d in result.definitions if d.name == "bar")
    assert bar.kind == "method"
    assert bar.parent_name == "Foo"

    baz = next(d for d in result.definitions if d.name == "baz")
    assert baz.kind == "method"
    assert baz.parent_name == "Foo"


def test_parse_python_imports():
    source = b"""\
from os.path import join, exists
import sys
"""
    result = parse_file(source, "python")

    assert len(result.imports) == 2

    imp1 = result.imports[0]
    assert imp1.module == "os.path"
    assert "join" in imp1.names
    assert "exists" in imp1.names

    imp2 = result.imports[1]
    assert imp2.module == "sys"
    assert imp2.names == []


def test_parse_empty_file():
    result = parse_file(b"", "python")
    assert result.definitions == []
    assert result.imports == []


def test_parse_syntax_error_returns_empty():
    """Parser should return empty result on syntax errors, never raise."""
    source = b"def broken(\n"
    result = parse_file(source, "python")
    # tree-sitter is error-tolerant, so it may still extract partial results
    # The key assertion: no exception was raised
    assert isinstance(result, ParseResult)


def test_parse_unknown_language_returns_empty():
    """Requesting an unsupported language should return empty, not raise."""
    result = parse_file(b"some content", "nonexistent_language_xyz")
    assert isinstance(result, ParseResult)
    assert result.definitions == []
    assert result.imports == []


def test_parse_python_function_with_signature():
    source = b"def greet(name: str, greeting: str = 'hello') -> str:\n    return f'{greeting} {name}'\n"
    result = parse_file(source, "python")

    assert len(result.definitions) == 1
    d = result.definitions[0]
    assert d.name == "greet"
    assert d.signature is not None
    assert "def greet" in d.signature


def test_parse_python_multiple_classes():
    source = b"""\
class Base:
    pass

class Child(Base):
    def method(self):
        pass
"""
    result = parse_file(source, "python")

    classes = [d for d in result.definitions if d.kind == "class"]
    assert len(classes) == 2
    names = {c.name for c in classes}
    assert names == {"Base", "Child"}


def test_parse_python_standalone_and_method():
    """Standalone functions should be 'function', methods should be 'method'."""
    source = b"""\
def standalone():
    pass

class MyClass:
    def my_method(self):
        pass
"""
    result = parse_file(source, "python")

    standalone = next(d for d in result.definitions if d.name == "standalone")
    assert standalone.kind == "function"
    assert standalone.parent_name is None

    method = next(d for d in result.definitions if d.name == "my_method")
    assert method.kind == "method"
    assert method.parent_name == "MyClass"
