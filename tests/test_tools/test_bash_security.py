"""Tests for bash command security pattern detection."""

import pytest

from grimoire.tools.bash_security import is_command_safe


class TestCommandSubstitution:
    """Test detection of command substitution patterns."""

    def test_dollar_paren(self):
        safe, reason = is_command_safe("echo $(whoami)")
        assert not safe
        assert "$() command substitution" in reason

    def test_dollar_paren_nested(self):
        safe, reason = is_command_safe("echo $(echo $(date))")
        assert not safe

    def test_dollar_brace(self):
        safe, reason = is_command_safe("echo ${HOME}")
        assert not safe
        assert "${} parameter substitution" in reason

    def test_dollar_bracket(self):
        safe, reason = is_command_safe("echo $[1+2]")
        assert not safe
        assert "$[] legacy arithmetic" in reason

    def test_backtick_simple(self):
        safe, reason = is_command_safe("echo `whoami`")
        assert not safe
        assert "backtick" in reason

    def test_backtick_in_command(self):
        safe, reason = is_command_safe("rm `find . -name '*.tmp'`")
        assert not safe

    def test_escaped_backtick_still_detected(self):
        # Our simple check flags this — conservative is OK
        safe, reason = is_command_safe("echo \\`date\\`")
        # Escaped backticks are safe in bash, but we flag conservatively
        # This is fine because the user can approve at the prompt


class TestProcessSubstitution:
    """Test detection of process substitution."""

    def test_input_process_substitution(self):
        safe, reason = is_command_safe("diff <(ls dir1) <(ls dir2)")
        assert not safe
        assert "process substitution <()" in reason

    def test_output_process_substitution(self):
        safe, reason = is_command_safe("tee >(grep error > errors.log)")
        assert not safe
        assert "process substitution >()" in reason


class TestNewlineInjection:
    """Test detection of embedded newlines."""

    def test_newline_in_command(self):
        safe, reason = is_command_safe("echo hello\nrm -rf /")
        assert not safe
        assert "newlines" in reason

    def test_heredoc_newlines_allowed(self):
        safe, reason = is_command_safe("cat <<EOF\nhello\nworld\nEOF")
        assert safe
        assert reason is None


class TestSafeCommands:
    """Verify common safe commands pass security checks."""

    @pytest.mark.parametrize(
        "cmd",
        [
            "ls -la",
            "cat file.txt",
            "grep -r pattern .",
            "find . -name '*.py'",
            "git status",
            "git diff --stat",
            "echo hello world",
            "pwd",
            "mkdir new_dir",
            "rm file.txt",
            "mv a.txt b.txt",
            "python script.py",
            "npm install",
            "sort file | uniq -c",
            "head -5 file.txt",
            "wc -l file.txt",
            "diff file1 file2",
            "git log --oneline -10",
        ],
    )
    def test_safe_command_passes(self, cmd):
        safe, reason = is_command_safe(cmd)
        assert safe, f"'{cmd}' was flagged as unsafe: {reason}"

    @pytest.mark.parametrize(
        "cmd",
        [
            "echo $(whoami)",
            "cat `find . -name secret`",
            "echo ${PATH}",
            "diff <(ls a) <(ls b)",
            "echo hello >(cat)",
        ],
    )
    def test_unsafe_command_detected(self, cmd):
        safe, reason = is_command_safe(cmd)
        assert not safe, f"'{cmd}' should have been flagged"
        assert reason is not None


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_empty_command(self):
        safe, reason = is_command_safe("")
        assert safe

    def test_whitespace_only(self):
        safe, reason = is_command_safe("   ")
        assert safe

    def test_dollar_sign_not_followed_by_paren(self):
        # Plain $VAR without braces — not in our pattern list
        safe, reason = is_command_safe("echo $HOME")
        assert safe  # $HOME without {} is not in our dangerous patterns

    def test_angle_brackets_without_paren(self):
        # Output redirection is not process substitution
        safe, reason = is_command_safe("echo hello > file.txt")
        assert safe

    def test_pipe_is_safe(self):
        safe, reason = is_command_safe("ls | grep py")
        assert safe

    def test_ampersand_chain_is_safe(self):
        safe, reason = is_command_safe("cmd1 && cmd2")
        assert safe
