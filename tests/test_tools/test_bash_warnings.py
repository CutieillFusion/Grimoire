"""Tests for destructive command warning detection."""

import pytest

from grimoire.tools.bash_warnings import get_destructive_warning


class TestGitWarnings:
    """Test detection of dangerous git operations."""

    def test_git_reset_hard(self):
        assert get_destructive_warning("git reset --hard") is not None
        assert "uncommitted changes" in get_destructive_warning("git reset --hard HEAD")

    def test_git_reset_soft_no_warning(self):
        assert get_destructive_warning("git reset --soft HEAD~1") is None

    def test_git_reset_mixed_no_warning(self):
        assert get_destructive_warning("git reset HEAD~1") is None

    def test_git_push_force(self):
        w = get_destructive_warning("git push --force origin main")
        assert w is not None
        assert "remote history" in w

    def test_git_push_force_with_lease(self):
        w = get_destructive_warning("git push --force-with-lease origin main")
        assert w is not None
        assert "remote history" in w

    def test_git_push_f_short(self):
        w = get_destructive_warning("git push -f origin main")
        assert w is not None

    def test_git_push_normal_no_warning(self):
        assert get_destructive_warning("git push origin main") is None

    def test_git_clean_force(self):
        w = get_destructive_warning("git clean -fd")
        assert w is not None
        assert "untracked files" in w

    def test_git_clean_dry_run_no_warning(self):
        assert get_destructive_warning("git clean -n") is None
        assert get_destructive_warning("git clean --dry-run") is None

    def test_git_checkout_dot(self):
        w = get_destructive_warning("git checkout -- .")
        assert w is not None
        assert "working tree" in w

    def test_git_checkout_branch_no_warning(self):
        assert get_destructive_warning("git checkout main") is None

    def test_git_restore_dot(self):
        w = get_destructive_warning("git restore -- .")
        assert w is not None
        assert "working tree" in w

    def test_git_stash_drop(self):
        w = get_destructive_warning("git stash drop")
        assert w is not None
        assert "stashed" in w

    def test_git_stash_clear(self):
        w = get_destructive_warning("git stash clear")
        assert w is not None

    def test_git_stash_list_no_warning(self):
        assert get_destructive_warning("git stash list") is None

    def test_git_branch_force_delete(self):
        w = get_destructive_warning("git branch -D feature")
        assert w is not None
        assert "force-delete" in w

    def test_git_branch_normal_delete_no_warning(self):
        assert get_destructive_warning("git branch -d feature") is None

    def test_git_no_verify(self):
        w = get_destructive_warning("git commit --no-verify -m 'msg'")
        assert w is not None
        assert "hooks" in w

    def test_git_push_no_verify(self):
        w = get_destructive_warning("git push --no-verify")
        assert w is not None

    def test_git_commit_amend(self):
        w = get_destructive_warning("git commit --amend -m 'new msg'")
        assert w is not None
        assert "rewrite" in w

    def test_git_commit_normal_no_warning(self):
        assert get_destructive_warning("git commit -m 'msg'") is None


class TestFileWarnings:
    """Test detection of dangerous file operations."""

    def test_rm_rf(self):
        w = get_destructive_warning("rm -rf /tmp/stuff")
        assert w is not None
        assert "recursively force" in w

    def test_rm_recursive(self):
        w = get_destructive_warning("rm -r dir/")
        assert w is not None
        assert "recursively" in w

    def test_rm_force(self):
        w = get_destructive_warning("rm -f file")
        assert w is not None
        assert "force" in w

    def test_rm_simple_no_warning(self):
        # Plain rm without -r or -f does not trigger
        assert get_destructive_warning("rm file.txt") is None

    def test_rm_rf_in_chain(self):
        w = get_destructive_warning("echo removing && rm -rf dir")
        assert w is not None

    def test_rm_fr_reversed_flags(self):
        w = get_destructive_warning("rm -fr dir/")
        assert w is not None


class TestDatabaseWarnings:
    """Test detection of dangerous database operations."""

    def test_drop_table(self):
        w = get_destructive_warning("DROP TABLE users;")
        assert w is not None
        assert "drop" in w.lower()

    def test_drop_database(self):
        w = get_destructive_warning("DROP DATABASE mydb;")
        assert w is not None

    def test_truncate_table(self):
        w = get_destructive_warning("TRUNCATE TABLE logs;")
        assert w is not None

    def test_delete_from_no_where(self):
        w = get_destructive_warning("DELETE FROM users;")
        assert w is not None
        assert "all rows" in w

    def test_select_no_warning(self):
        assert get_destructive_warning("SELECT * FROM users;") is None


class TestInfraWarnings:
    """Test detection of dangerous infrastructure operations."""

    def test_kubectl_delete(self):
        w = get_destructive_warning("kubectl delete pod my-pod")
        assert w is not None
        assert "Kubernetes" in w

    def test_kubectl_get_no_warning(self):
        assert get_destructive_warning("kubectl get pods") is None

    def test_terraform_destroy(self):
        w = get_destructive_warning("terraform destroy")
        assert w is not None
        assert "Terraform" in w

    def test_terraform_plan_no_warning(self):
        assert get_destructive_warning("terraform plan") is None


class TestSafeCommands:
    """Verify common safe commands produce no warnings."""

    @pytest.mark.parametrize(
        "cmd",
        [
            "ls -la",
            "cat file.txt",
            "git status",
            "git log --oneline",
            "git diff --stat",
            "grep -r pattern .",
            "find . -name '*.py'",
            "echo hello world",
            "pwd",
            "whoami",
            "python --version",
            "npm install",
            "docker ps",
        ],
    )
    def test_safe_command_no_warning(self, cmd):
        assert get_destructive_warning(cmd) is None
