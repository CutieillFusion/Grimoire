"""Shared test fixtures."""

import pytest

from grimoire.core.tool import ToolUseContext


@pytest.fixture
def tool_context(tmp_path):
    """A ToolUseContext with a temporary working directory."""
    return ToolUseContext(cwd=str(tmp_path))


@pytest.fixture
def sample_file(tmp_path):
    """Create a sample file for testing."""
    f = tmp_path / "test.txt"
    f.write_text("line 1\nline 2\nline 3\n")
    return f
