"""Tests for Bash tool and read-only command detection."""

import pytest

from grimoire.tools.bash import (
    BashInput,
    BashTool,
    _is_silent_command,
    _strip_empty_lines,
    is_command_readonly,
)


# ═══════════════════════════════════════════════════════════════════════════
# Read-only command detection
# ═══════════════════════════════════════════════════════════════════════════


class TestIsCommandReadonly:
    """Test the basic read-only command allowlist."""

    def test_safe_single_commands(self):
        for cmd in ["ls", "cat file.txt", "head -5 f", "pwd", "whoami", "date"]:
            assert is_command_readonly(cmd), f"{cmd} should be read-only"

    def test_safe_git_commands(self):
        for cmd in ["git status", "git log --oneline -5", "git diff", "git branch"]:
            assert is_command_readonly(cmd), f"{cmd} should be read-only"

    def test_unsafe_git_commands(self):
        for cmd in ["git push", "git commit -m x", "git reset --hard", "git checkout ."]:
            assert not is_command_readonly(cmd), f"{cmd} should NOT be read-only"

    def test_unsafe_commands(self):
        for cmd in ["rm file", "rm -rf /", "mkdir dir", "touch f", "mv a b", "cp a b"]:
            assert not is_command_readonly(cmd), f"{cmd} should NOT be read-only"

    def test_redirects_are_unsafe(self):
        assert not is_command_readonly("echo hello > file.txt")
        assert not is_command_readonly("cat a >> b")

    def test_pipes_all_safe(self):
        assert is_command_readonly("ls | grep py")
        assert is_command_readonly("cat file.txt | sort | uniq")
        assert is_command_readonly("find . -name '*.py' | head")

    def test_pipes_with_unsafe(self):
        assert not is_command_readonly("cat file | tee output.txt")

    def test_chain_operators(self):
        assert is_command_readonly("ls && pwd")
        assert not is_command_readonly("ls && rm file")

    def test_empty_command(self):
        assert is_command_readonly("")
        assert is_command_readonly("   ")


# ═══════════════════════════════════════════════════════════════════════════
# Git flag-level validation
# ═══════════════════════════════════════════════════════════════════════════


class TestGitFlagValidation:
    """Test flag-level read-only validation for git commands."""

    # ── git diff ──────────────────────────────────────────────────────────

    def test_git_diff_basic(self):
        assert is_command_readonly("git diff")

    def test_git_diff_stat(self):
        assert is_command_readonly("git diff --stat")

    def test_git_diff_name_only(self):
        assert is_command_readonly("git diff --name-only")

    def test_git_diff_cached(self):
        assert is_command_readonly("git diff --cached")

    def test_git_diff_multiple_flags(self):
        assert is_command_readonly("git diff --stat --name-only --cached")

    def test_git_diff_with_path(self):
        assert is_command_readonly("git diff HEAD~1 -- src/")

    def test_git_diff_compact_summary(self):
        assert is_command_readonly("git diff --compact-summary")

    # ── git log ──────────────────────────────────────────────────────────

    def test_git_log_basic(self):
        assert is_command_readonly("git log")

    def test_git_log_oneline(self):
        assert is_command_readonly("git log --oneline")

    def test_git_log_graph(self):
        assert is_command_readonly("git log --oneline --graph --all")

    def test_git_log_n_limit(self):
        assert is_command_readonly("git log -n 10")

    def test_git_log_author_grep(self):
        assert is_command_readonly("git log --author=user --grep=fix")

    def test_git_log_format(self):
        assert is_command_readonly("git log --format='%H %s'")

    def test_git_log_since(self):
        assert is_command_readonly("git log --since='2024-01-01'")

    def test_git_log_patch(self):
        assert is_command_readonly("git log -p")

    # ── git status ────────────────────────────────────────────────────────

    def test_git_status_basic(self):
        assert is_command_readonly("git status")

    def test_git_status_short(self):
        assert is_command_readonly("git status -s")

    def test_git_status_porcelain(self):
        assert is_command_readonly("git status --porcelain")

    def test_git_status_branch(self):
        assert is_command_readonly("git status -sb")

    # ── git show ──────────────────────────────────────────────────────────

    def test_git_show_basic(self):
        assert is_command_readonly("git show HEAD")

    def test_git_show_stat(self):
        assert is_command_readonly("git show --stat HEAD")

    def test_git_show_name_only(self):
        assert is_command_readonly("git show --name-only")

    # ── git blame ─────────────────────────────────────────────────────────

    def test_git_blame_basic(self):
        assert is_command_readonly("git blame file.py")

    def test_git_blame_line_range(self):
        assert is_command_readonly("git blame -L 10,20 file.py")

    def test_git_blame_show_email(self):
        assert is_command_readonly("git blame -e file.py")

    # ── git branch ────────────────────────────────────────────────────────

    def test_git_branch_list(self):
        assert is_command_readonly("git branch")

    def test_git_branch_all(self):
        assert is_command_readonly("git branch -a")

    def test_git_branch_verbose(self):
        assert is_command_readonly("git branch -vv")

    def test_git_branch_remote(self):
        assert is_command_readonly("git branch -r")

    def test_git_branch_contains(self):
        assert is_command_readonly("git branch --contains HEAD")

    # ── git config (read vs write) ────────────────────────────────────────

    def test_git_config_get(self):
        assert is_command_readonly("git config --get user.name")

    def test_git_config_get_all(self):
        assert is_command_readonly("git config --get-all remote.origin.url")

    def test_git_config_list(self):
        assert is_command_readonly("git config --list")

    def test_git_config_set_is_write(self):
        assert not is_command_readonly("git config user.name 'New Name'")

    # ── git write commands ────────────────────────────────────────────────

    def test_git_push(self):
        assert not is_command_readonly("git push origin main")

    def test_git_push_force(self):
        assert not is_command_readonly("git push --force origin main")

    def test_git_commit(self):
        assert not is_command_readonly("git commit -m 'msg'")

    def test_git_merge(self):
        assert not is_command_readonly("git merge feature")

    def test_git_rebase(self):
        assert not is_command_readonly("git rebase main")

    def test_git_reset(self):
        assert not is_command_readonly("git reset HEAD~1")

    def test_git_checkout(self):
        assert not is_command_readonly("git checkout main")

    def test_git_add(self):
        assert not is_command_readonly("git add .")

    def test_git_rm(self):
        assert not is_command_readonly("git rm file.txt")

    def test_git_clean(self):
        assert not is_command_readonly("git clean -fd")

    def test_git_pull(self):
        assert not is_command_readonly("git pull origin main")

    def test_git_clone(self):
        assert not is_command_readonly("git clone https://github.com/user/repo")

    # ── git stash (mixed) ─────────────────────────────────────────────────

    def test_git_stash_bare_is_readonly(self):
        # bare "git stash" with no sub-subcommand
        assert is_command_readonly("git stash")

    def test_git_stash_list(self):
        assert is_command_readonly("git stash list")

    def test_git_stash_show(self):
        assert is_command_readonly("git stash show")

    def test_git_stash_push_is_write(self):
        assert not is_command_readonly("git stash push")

    def test_git_stash_pop_is_write(self):
        assert not is_command_readonly("git stash pop")

    def test_git_stash_drop_is_write(self):
        assert not is_command_readonly("git stash drop")

    def test_git_stash_clear_is_write(self):
        assert not is_command_readonly("git stash clear")

    # ── git other read-only ───────────────────────────────────────────────

    def test_git_remote_v(self):
        assert is_command_readonly("git remote -v")

    def test_git_tag_list(self):
        assert is_command_readonly("git tag -l")

    def test_git_ls_files(self):
        assert is_command_readonly("git ls-files")

    def test_git_rev_parse(self):
        assert is_command_readonly("git rev-parse HEAD")

    def test_git_rev_parse_show_toplevel(self):
        assert is_command_readonly("git rev-parse --show-toplevel")


# ═══════════════════════════════════════════════════════════════════════════
# find flag validation
# ═══════════════════════════════════════════════════════════════════════════


class TestFindFlagValidation:
    """Test that find's dangerous flags are blocked."""

    def test_find_basic(self):
        assert is_command_readonly("find .")

    def test_find_name(self):
        assert is_command_readonly("find . -name '*.py'")

    def test_find_type(self):
        assert is_command_readonly("find . -type f -name '*.txt'")

    def test_find_exec_blocked(self):
        assert not is_command_readonly("find . -exec rm {} \\;")

    def test_find_execdir_blocked(self):
        assert not is_command_readonly("find . -execdir echo {} \\;")

    def test_find_delete_blocked(self):
        assert not is_command_readonly("find . -name '*.tmp' -delete")

    def test_find_ok_blocked(self):
        assert not is_command_readonly("find . -ok rm {} \\;")

    def test_find_fprint_blocked(self):
        assert not is_command_readonly("find . -fprint output.txt")


# ═══════════════════════════════════════════════════════════════════════════
# Output helpers
# ═══════════════════════════════════════════════════════════════════════════


class TestStripEmptyLines:
    """Test stripping leading/trailing blank lines."""

    def test_strip_leading(self):
        assert _strip_empty_lines("\n\nhello\nworld") == "hello\nworld"

    def test_strip_trailing(self):
        assert _strip_empty_lines("hello\nworld\n\n\n") == "hello\nworld"

    def test_strip_both(self):
        assert _strip_empty_lines("\n\nhello\n\n") == "hello"

    def test_no_stripping_needed(self):
        assert _strip_empty_lines("hello\nworld") == "hello\nworld"

    def test_all_empty(self):
        assert _strip_empty_lines("\n\n\n") == ""

    def test_empty_string(self):
        assert _strip_empty_lines("") == ""

    def test_preserves_internal_blank_lines(self):
        assert _strip_empty_lines("a\n\nb") == "a\n\nb"

    def test_whitespace_only_lines(self):
        assert _strip_empty_lines("  \nhello\n  ") == "hello"


class TestIsSilentCommand:
    """Test silent command detection for 'Done' output."""

    def test_silent_commands(self):
        assert _is_silent_command("mkdir dir")
        assert _is_silent_command("touch file")
        assert _is_silent_command("rm file")
        assert _is_silent_command("mv a b")
        assert _is_silent_command("cp a b")
        assert _is_silent_command("chmod 644 file")

    def test_non_silent_commands(self):
        assert not _is_silent_command("echo hello")
        assert not _is_silent_command("ls")
        assert not _is_silent_command("cat file")
        assert not _is_silent_command("git status")

    def test_silent_chain(self):
        assert _is_silent_command("mkdir -p dir && touch dir/file")

    def test_mixed_chain_not_silent(self):
        assert not _is_silent_command("mkdir dir && echo done")


# ═══════════════════════════════════════════════════════════════════════════
# Bash tool execution (integration tests)
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_bash_executes_command(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="echo hello"), tool_context)
    assert not result.is_error
    assert "hello" in result.content


@pytest.mark.asyncio
async def test_bash_captures_stderr(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="echo err >&2"), tool_context)
    assert "err" in result.content


@pytest.mark.asyncio
async def test_bash_exit_code(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="exit 1"), tool_context)
    assert result.is_error
    assert "Exit code: 1" in result.content


@pytest.mark.asyncio
async def test_bash_timeout(tool_context):
    tool = BashTool()
    result = await tool.call(BashInput(command="sleep 10", timeout=500), tool_context)
    assert result.is_error
    assert "timed out" in result.content


# ── Semantic exit codes ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_grep_no_matches_not_error(tool_context, tmp_path):
    """grep returning 1 (no matches) should not be flagged as error."""
    f = tmp_path / "test.txt"
    f.write_text("hello world\n")
    tool = BashTool()
    result = await tool.call(
        BashInput(command=f"grep nonexistent {f}"),
        tool_context,
    )
    assert not result.is_error
    assert "No matches found" in result.content


@pytest.mark.asyncio
async def test_grep_with_matches_succeeds(tool_context, tmp_path):
    """grep returning 0 (matches found) should succeed normally."""
    f = tmp_path / "test.txt"
    f.write_text("hello world\n")
    tool = BashTool()
    result = await tool.call(
        BashInput(command=f"grep hello {f}"),
        tool_context,
    )
    assert not result.is_error
    assert "hello world" in result.content


@pytest.mark.asyncio
async def test_diff_files_differ_not_error(tool_context, tmp_path):
    """diff returning 1 (files differ) should not be flagged as error."""
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("line1\n")
    b.write_text("line2\n")
    tool = BashTool()
    result = await tool.call(
        BashInput(command=f"diff {a} {b}"),
        tool_context,
    )
    assert not result.is_error
    assert "Files differ" in result.content


@pytest.mark.asyncio
async def test_diff_files_same_succeeds(tool_context, tmp_path):
    """diff returning 0 (files identical) should succeed."""
    f = tmp_path / "same.txt"
    f.write_text("content\n")
    tool = BashTool()
    result = await tool.call(
        BashInput(command=f"diff {f} {f}"),
        tool_context,
    )
    assert not result.is_error


@pytest.mark.asyncio
async def test_test_condition_false_not_error(tool_context, tmp_path):
    """test returning 1 (condition false) should not be error."""
    tool = BashTool()
    result = await tool.call(
        BashInput(command=f"test -f {tmp_path}/nonexistent"),
        tool_context,
    )
    assert not result.is_error
    assert "Condition is false" in result.content


# ── Silent command output ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_silent_command_shows_done(tool_context, tmp_path):
    """Commands like mkdir that produce no output should show 'Done'."""
    tool = BashTool()
    result = await tool.call(
        BashInput(command=f"mkdir {tmp_path}/newdir"),
        tool_context,
    )
    assert not result.is_error
    assert result.content == "Done"


@pytest.mark.asyncio
async def test_non_silent_command_shows_no_output(tool_context):
    """Non-silent commands with no output should show '(no output)'."""
    tool = BashTool()
    result = await tool.call(
        BashInput(command="true"),
        tool_context,
    )
    assert not result.is_error
    # 'true' is not in SILENT_COMMANDS, so it should show "(no output)"
    assert result.content == "(no output)"


# ── Output stripping ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_output_strips_empty_lines(tool_context):
    """Leading/trailing blank lines should be stripped from output."""
    tool = BashTool()
    result = await tool.call(
        BashInput(command="echo ''; echo hello; echo ''"),
        tool_context,
    )
    assert not result.is_error
    # The actual content should not have leading/trailing blank lines
    assert not result.content.startswith("\n")


# ── Permission checks ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_check_permissions_safe_command(tool_context):
    """Safe commands should pass permission checks."""
    tool = BashTool()
    result = await tool.check_permissions(
        BashInput(command="ls -la"),
        tool_context,
    )
    assert result.allowed
    assert result.warning is None


@pytest.mark.asyncio
async def test_check_permissions_destructive_warning(tool_context):
    """Destructive commands should return a warning."""
    tool = BashTool()
    result = await tool.check_permissions(
        BashInput(command="git reset --hard HEAD"),
        tool_context,
    )
    assert result.allowed  # Warning is informational, doesn't block
    assert result.warning is not None
    assert "uncommitted changes" in result.warning


@pytest.mark.asyncio
async def test_check_permissions_security_blocks(tool_context):
    """Commands with injection patterns should be blocked."""
    tool = BashTool()
    result = await tool.check_permissions(
        BashInput(command="echo $(whoami)"),
        tool_context,
    )
    assert not result.allowed
    assert "Security" in result.reason


@pytest.mark.asyncio
async def test_check_permissions_heredoc_allowed(tool_context):
    """Heredocs should not trigger security blocks."""
    tool = BashTool()
    result = await tool.check_permissions(
        BashInput(command="cat <<EOF\nhello\nEOF"),
        tool_context,
    )
    assert result.allowed


# ═══════════════════════════════════════════════════════════════════════════
# Comprehensive read-only edge cases
# ═══════════════════════════════════════════════════════════════════════════


class TestReadonlyEdgeCases:
    """Edge cases for the read-only detection system."""

    def test_unknown_command_not_readonly(self):
        assert not is_command_readonly("some_random_script.sh")

    def test_python_not_readonly(self):
        assert not is_command_readonly("python script.py")

    def test_npm_not_readonly(self):
        assert not is_command_readonly("npm install")

    def test_process_substitution_redirect_not_confused(self):
        # >( is process substitution, not output redirect
        # But our regex check sees > and flags it
        # This is actually correct — >( is a write operation
        assert not is_command_readonly("tee >(cat)")

    def test_multiple_pipes_all_safe(self):
        assert is_command_readonly("cat a | grep b | sort | uniq | head -5")

    def test_semicolon_chain_all_safe(self):
        assert is_command_readonly("ls; pwd; date")

    def test_semicolon_chain_with_unsafe(self):
        assert not is_command_readonly("ls; rm file")

    def test_or_chain_all_safe(self):
        assert is_command_readonly("cat file || echo 'not found'")

    def test_or_chain_with_unsafe(self):
        assert not is_command_readonly("cat file || rm file")

    def test_git_bare_command(self):
        # Just "git" alone — no subcommand
        assert not is_command_readonly("git")
