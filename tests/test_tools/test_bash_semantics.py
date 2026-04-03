"""Tests for bash command exit-code semantics."""

import pytest

from grimoire.tools.bash_semantics import (
    _extract_base_command,
    interpret_command_result,
)


class TestExtractBaseCommand:
    """Test extraction of the primary command from complex command lines."""

    def test_simple_command(self):
        assert _extract_base_command("grep pattern file") == "grep"

    def test_pipeline_uses_last_command(self):
        assert _extract_base_command("ls | grep py") == "grep"
        assert _extract_base_command("cat file | sort | uniq") == "uniq"
        assert _extract_base_command("find . -name '*.py' | wc -l") == "wc"

    def test_chain_uses_last_segment(self):
        assert _extract_base_command("cd dir && grep pattern file") == "grep"
        assert _extract_base_command("ls || echo fallback") == "echo"
        assert _extract_base_command("cmd1; cmd2; diff a b") == "diff"

    def test_mixed_pipe_and_chain(self):
        assert _extract_base_command("ls && cat file | grep foo") == "grep"

    def test_empty_command(self):
        assert _extract_base_command("") == ""
        assert _extract_base_command("   ") == ""

    def test_single_word_command(self):
        assert _extract_base_command("pwd") == "pwd"


class TestInterpretCommandResult:
    """Test semantic exit code interpretation for various commands."""

    # ── grep / rg ────────────────────────────────────────────────────────

    def test_grep_exit_0_is_success(self):
        is_error, msg = interpret_command_result("grep pattern file", 0, "match", "")
        assert not is_error
        assert msg is None

    def test_grep_exit_1_is_no_matches(self):
        is_error, msg = interpret_command_result("grep pattern file", 1, "", "")
        assert not is_error
        assert msg == "No matches found"

    def test_grep_exit_2_is_error(self):
        is_error, msg = interpret_command_result("grep pattern file", 2, "", "error")
        assert is_error
        assert msg is None

    def test_rg_exit_1_is_no_matches(self):
        is_error, msg = interpret_command_result("rg pattern", 1, "", "")
        assert not is_error
        assert msg == "No matches found"

    def test_rg_exit_2_is_error(self):
        is_error, msg = interpret_command_result("rg pattern", 2, "", "")
        assert is_error

    def test_grep_in_pipeline_uses_grep_semantics(self):
        is_error, msg = interpret_command_result("ls | grep nonexistent", 1, "", "")
        assert not is_error
        assert msg == "No matches found"

    # ── find ──────────────────────────────────────────────────────────────

    def test_find_exit_0_is_success(self):
        is_error, msg = interpret_command_result("find . -name '*.py'", 0, "/a.py", "")
        assert not is_error
        assert msg is None

    def test_find_exit_1_is_partial_success(self):
        is_error, msg = interpret_command_result("find / -name '*.py'", 1, "", "permission denied")
        assert not is_error
        assert msg == "Some directories were inaccessible"

    def test_find_exit_2_is_error(self):
        is_error, msg = interpret_command_result("find --bad-flag", 2, "", "error")
        assert is_error

    # ── diff ──────────────────────────────────────────────────────────────

    def test_diff_exit_0_no_differences(self):
        is_error, msg = interpret_command_result("diff a b", 0, "", "")
        assert not is_error
        assert msg is None

    def test_diff_exit_1_files_differ(self):
        is_error, msg = interpret_command_result("diff a b", 1, "< line1\n> line2", "")
        assert not is_error
        assert msg == "Files differ"

    def test_diff_exit_2_is_error(self):
        is_error, msg = interpret_command_result("diff a nonexistent", 2, "", "No such file")
        assert is_error

    # ── test / [ ─────────────────────────────────────────────────────────

    def test_test_exit_0_condition_true(self):
        is_error, msg = interpret_command_result("test -f file", 0, "", "")
        assert not is_error
        assert msg is None

    def test_test_exit_1_condition_false(self):
        is_error, msg = interpret_command_result("test -f nonexistent", 1, "", "")
        assert not is_error
        assert msg == "Condition is false"

    def test_test_exit_2_is_error(self):
        is_error, msg = interpret_command_result("test", 2, "", "error")
        assert is_error

    def test_bracket_exit_1_condition_false(self):
        is_error, msg = interpret_command_result("[ -f file ]", 1, "", "")
        assert not is_error
        assert msg == "Condition is false"

    # ── Default semantics ────────────────────────────────────────────────

    def test_unknown_command_exit_0_is_success(self):
        is_error, msg = interpret_command_result("mycmd", 0, "output", "")
        assert not is_error
        assert msg is None

    def test_unknown_command_exit_1_is_error(self):
        is_error, msg = interpret_command_result("mycmd", 1, "", "failed")
        assert is_error
        assert msg is None

    def test_cat_exit_1_is_error(self):
        """cat uses default semantics — exit 1 IS an error."""
        is_error, msg = interpret_command_result("cat nonexistent", 1, "", "No such file")
        assert is_error

    def test_ls_exit_2_is_error(self):
        is_error, msg = interpret_command_result("ls --bad-flag", 2, "", "error")
        assert is_error
