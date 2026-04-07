"""Snapshot tests for Grimoire UI widgets.

Run:
    uv run pytest tests/test_ui/test_snapshots.py
    uv run pytest tests/test_ui/test_snapshots.py --snapshot-update   # accept new baselines

HTML diff report is written to snapshot_report.html on failure.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text
from textual.app import App, ComposeResult
from textual.widgets.option_list import Option

if TYPE_CHECKING:
    from textual.pilot import Pilot


def _tool(name: str):
    """Get a tool instance by name for snapshot tests."""
    from grimoire.tools import create_tool_registry

    return create_tool_registry().get(name)

from grimoire.ui.app import (
    PROMPT_SYMBOL,
    AskUserPrompt,
    ChatDisplay,
    CommandDropdown,
    PermissionPrompt,
    PromptInput,
    StreamingIndicator,
)

# ── Harness Apps ─────────────────────────────────────────────────────────────
# Each is a minimal App that mounts a single widget for snapshot isolation.


class ChatDisplayApp(App):
    CSS = "Screen { background: $surface; }"

    def compose(self) -> ComposeResult:
        yield ChatDisplay(id="chat", highlight=True, markup=True, wrap=True)


class StreamingIndicatorApp(App):
    CSS = "Screen { background: $surface; layout: vertical; }"

    def compose(self) -> ComposeResult:
        yield StreamingIndicator(id="indicator")


class CommandDropdownApp(App):
    CSS = """
    Screen { background: $surface; layout: vertical; }
    CommandDropdown { display: block; height: auto; max-height: 10; }
    """

    def compose(self) -> ComposeResult:
        yield CommandDropdown(id="dropdown")


class PermissionPromptApp(App):
    CSS = """
    Screen { background: $surface; layout: vertical; }
    PermissionPrompt { display: block; height: auto; max-height: 10; }
    """

    def compose(self) -> ComposeResult:
        yield PermissionPrompt(id="perm")


class AskUserPromptApp(App):
    CSS = """
    Screen { background: $surface; layout: vertical; }
    AskUserPrompt { display: block; height: auto; max-height: 12; }
    """

    def compose(self) -> ComposeResult:
        yield AskUserPrompt(id="askuser")


class PromptInputApp(App):
    CSS = "Screen { background: $surface; layout: vertical; }"

    def compose(self) -> ComposeResult:
        yield PromptInput(
            placeholder=f" {PROMPT_SYMBOL} Type a message... (/ for commands)",
            id="input",
        )


# ── ChatDisplay snapshots ────────────────────────────────────────────────────


class TestChatDisplaySnapshots:
    def test_user_message(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.user_message("Hello, Grimoire!")

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_assistant_text(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.assistant_text("Here is my response with **bold** and `code`.")

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_assistant_text_multiline(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.assistant_text(
                "First line of response.\nSecond line with more detail.\n\n- bullet one\n- bullet two"
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_read(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/project/main.py"},
                "line 1\nline 2\nline 3\nline 4\nline 5",
                tool=_tool("Read"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_write(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Write",
                {"file_path": "/tmp/output.txt", "content": "hello\nworld\n"},
                "File written successfully.",
                tool=_tool("Write"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_edit(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Edit",
                {"file_path": "/home/user/app.py"},
                "Replaced 3 occurrences",
                tool=_tool("Edit"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_bash(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Bash",
                {"command": "git status"},
                "On branch main\nnothing to commit, working tree clean",
                tool=_tool("Bash"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_bash_long_output(self, snap_compare):
        """Bash with >4 lines of output -- verifies truncation."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            lines = [f"output line {i}" for i in range(1, 11)]
            chat.tool_summary("Bash", {"command": "find . -name '*.py'"}, "\n".join(lines), tool=_tool("Bash"))

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_glob(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary("Glob", {}, "Found 12 files matching **/*.py", tool=_tool("Glob"))

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_grep(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary("Grep", {}, "3 matches in 2 files for 'TODO'", tool=_tool("Grep"))

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_error(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Bash",
                {"command": "rm -rf /important"},
                "Permission denied: /important",
                is_error=True,
                tool=_tool("Bash"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_info_message(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.info("Press Ctrl+C again to quit.")

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_error_message(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.error("Connection failed: timeout after 30s")

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_conversation_flow(self, snap_compare):
        """A realistic multi-message conversation."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.user_message("Read my config file")
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/.config/app.toml"},
                "key = value\nother = setting\n",
                tool=_tool("Read"),
            )
            chat.assistant_text("I read your config. The `key` is set to `value`.")

        assert snap_compare(ChatDisplayApp(), terminal_size=(100, 30), run_before=setup)

    def test_streaming_in_progress(self, snap_compare):
        """Snapshot during an active stream."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.begin_stream()
            chat.update_stream("Partial response being stre")

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_conversation_with_askuser(self, snap_compare):
        """A conversation where the assistant asked the user a question (chat log only)."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.user_message("Refactor this module")
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/project/utils.py"},
                "\n".join(f"line {i}" for i in range(1, 20)),
                tool=_tool("Read"),
            )
            chat.write(Text(""))
            chat.write(Text.from_markup("  [bold]What kind of refactor would you like?[/bold]"))
            chat.info("  → Extract helper functions")
            chat.assistant_text("I'll extract the repeated logic into helper functions.")

        assert snap_compare(ChatDisplayApp(), terminal_size=(100, 30), run_before=setup)

    def test_conversation_with_permission(self, snap_compare):
        """A conversation showing a permission prompt flow (chat log only)."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.user_message("Fix the bug in main.py")
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/project/main.py"},
                "\n".join(f"line {i}" for i in range(1, 15)),
                tool=_tool("Read"),
            )
            chat.assistant_text("I found the issue. Let me fix it.")
            chat.write(Text(""))
            chat.write(Text.from_markup("  [dim]/home/user/project/main.py[/]"))
            chat.info("  Always allowing Edit this session.")
            chat.tool_summary(
                "Edit",
                {"file_path": "/home/user/project/main.py"},
                "Fixed off-by-one error on line 12",
                tool=_tool("Edit"),
            )
            chat.assistant_text("Done! Fixed the off-by-one error on line 12.")

        assert snap_compare(ChatDisplayApp(), terminal_size=(100, 30), run_before=setup)

    # ── Web tools ────────────────────────────────────────────────────────

    def test_tool_summary_web_search(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "WebSearch",
                {"query": "python asyncio best practices"},
                "1. Real Python — Async IO in Python\n2. Official docs — asyncio",
                tool=_tool("WebSearch"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_web_fetch(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "WebFetch",
                {"url": "https://docs.python.org/3/library/asyncio.html"},
                "<!DOCTYPE html>...",
                tool=_tool("WebFetch"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    # ── Task tools ───────────────────────────────────────────────────────

    def test_tool_summary_task_create(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "TaskCreate",
                {"subject": "Implement caching layer"},
                "Task #1 created successfully: Implement caching layer",
                tool=_tool("TaskCreate"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_task_update(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "TaskUpdate",
                {"taskId": "1", "status": "completed"},
                "Updated task #1 status",
                tool=_tool("TaskUpdate"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_task_list(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "TaskList",
                {},
                "#1. [completed] Implement caching\n#2. [in_progress] Write tests",
                tool=_tool("TaskList"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    # ── Skill tool ───────────────────────────────────────────────────────

    def test_tool_summary_skill(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Skill",
                {"skill": "review-pr", "args": "42"},
                "Skill 'review-pr' activated.",
                tool=_tool("Skill"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    # ── Agent results ────────────────────────────────────────────────────

    def test_agent_result_sync(self, snap_compare):
        """Completed synchronous agent."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.add_tool_result(
                "Agent", {"prompt": "Find all TODOs"},
                "Agent 'explore' completed (5 tool uses, 12.3k tokens, 8.2s).\n\nFound 3 TODOs.",
                metadata={
                    "agent_type": "sync_complete",
                    "agent_name": "explore",
                    "description": "Find TODOs",
                    "tool_uses": 5,
                    "total_tokens": 12300,
                    "duration_seconds": 8.2,
                    "model": "haiku",
                    "text": "Found 3 TODOs in the codebase:\n- src/main.py:42\n- src/utils.py:18",
                },
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_agent_result_async_launch(self, snap_compare):
        """Background agent launched."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.add_tool_result(
                "Agent", {"prompt": "Run verification"},
                "Background agent 'verify' launched.",
                metadata={
                    "agent_type": "async_launch",
                    "agent_name": "verify",
                    "agent_id": "agent-a1b2c3d4",
                    "description": "Verify implementation",
                },
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    # ── Read batching ────────────────────────────────────────────────────

    def test_read_batching_single(self, snap_compare):
        """Single read via add_tool_result shows file name inline."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.add_tool_result(
                "Read",
                {"file_path": "/home/user/project/config.toml"},
                "key = value\nother = setting",
            )
            chat.flush_reads()

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_read_batching_multiple(self, snap_compare):
        """Multiple consecutive reads show a batched counter."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.add_tool_result(
                "Read",
                {"file_path": "/home/user/src/main.py"},
                "\n".join(f"line {i}" for i in range(1, 50)),
            )
            chat.add_tool_result(
                "Read",
                {"file_path": "/home/user/src/utils.py"},
                "\n".join(f"line {i}" for i in range(1, 30)),
            )
            chat.add_tool_result(
                "Read",
                {"file_path": "/home/user/src/config.py"},
                "\n".join(f"line {i}" for i in range(1, 10)),
            )
            chat.flush_reads()

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    # ── Edge cases ───────────────────────────────────────────────────────

    def test_tool_summary_bash_empty_output(self, snap_compare):
        """Bash with empty output."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary("Bash", {"command": "mkdir -p /tmp/test"}, "", tool=_tool("Bash"))

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_edit_error(self, snap_compare):
        """Edit that failed."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary(
                "Edit",
                {"file_path": "/home/user/project/missing.py"},
                "Error: File not found",
                is_error=True,
                tool=_tool("Edit"),
            )

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    def test_tool_summary_unknown_tool(self, snap_compare):
        """Unknown tool falls back to default rendering."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.tool_summary("CustomTool", {"arg": "value"}, "Some result")

        assert snap_compare(ChatDisplayApp(), run_before=setup)

    # ── Multi-tool conversation ──────────────────────────────────────────

    def test_conversation_with_multiple_tools(self, snap_compare):
        """Conversation using search, edit, and bash tools."""

        async def setup(pilot: Pilot) -> None:
            chat = pilot.app.query_one("#chat", ChatDisplay)
            chat.user_message("Find and fix the TODO in utils.py")
            chat.tool_summary(
                "Grep", {}, "src/utils.py:42: # TODO: handle edge case",
                tool=_tool("Grep"),
            )
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/src/utils.py"},
                "\n".join(f"line {i}" for i in range(1, 60)),
                tool=_tool("Read"),
            )
            chat.tool_summary(
                "Edit",
                {"file_path": "/home/user/src/utils.py"},
                "Added edge case handling on line 42",
                tool=_tool("Edit"),
            )
            chat.tool_summary(
                "Bash",
                {"command": "uv run pytest tests/ -v"},
                "collected 12 items\n\n12 passed in 1.2s",
                tool=_tool("Bash"),
            )
            chat.assistant_text("Fixed the TODO and all tests pass.")

        assert snap_compare(ChatDisplayApp(), terminal_size=(100, 30), run_before=setup)


# ── StreamingIndicator snapshots ─────────────────────────────────────────────


class TestStreamingIndicatorSnapshots:
    def test_thinking(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            ind = pilot.app.query_one("#indicator", StreamingIndicator)
            ind.show_streaming()

        assert snap_compare(StreamingIndicatorApp(), run_before=setup)

    def test_running_tool(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            ind = pilot.app.query_one("#indicator", StreamingIndicator)
            ind.show_streaming(tool_name="Bash")

        assert snap_compare(StreamingIndicatorApp(), run_before=setup)

    def test_hidden(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            ind = pilot.app.query_one("#indicator", StreamingIndicator)
            ind.show_streaming()
            ind.hide()

        assert snap_compare(StreamingIndicatorApp(), run_before=setup)


# ── CommandDropdown snapshots ────────────────────────────────────────────────


class TestCommandDropdownSnapshots:
    def test_empty(self, snap_compare):
        """Dropdown with no options -- just the empty widget."""
        assert snap_compare(CommandDropdownApp())

    def test_with_options(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            dd = pilot.app.query_one("#dropdown", CommandDropdown)
            dd.add_option(Option("  /help                Show help", id="help"))
            dd.add_option(Option("  /clear               Clear chat", id="clear"))
            dd.add_option(Option("  /commit              Create a commit", id="commit"))
            dd.add_option(Option("  /diff                Show git diff", id="diff"))
            dd.highlighted = 0

        assert snap_compare(CommandDropdownApp(), run_before=setup)

    def test_highlighted_second(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            dd = pilot.app.query_one("#dropdown", CommandDropdown)
            dd.add_option(Option("  /help                Show help", id="help"))
            dd.add_option(Option("  /clear               Clear chat", id="clear"))
            dd.add_option(Option("  /commit              Create a commit", id="commit"))
            dd.highlighted = 1

        assert snap_compare(CommandDropdownApp(), run_before=setup)


# ── PermissionPrompt snapshots ───────────────────────────────────────────────


class TestPermissionPromptSnapshots:
    def test_three_choices(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            perm = pilot.app.query_one("#perm", PermissionPrompt)
            perm.set_choices(
                [
                    ("allow", "Yes, allow Bash"),
                    ("always", "Yes, allow all Bash this session"),
                    ("deny", "No, deny"),
                ]
            )

        assert snap_compare(PermissionPromptApp(), run_before=setup)

    def test_highlighted_deny(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            perm = pilot.app.query_one("#perm", PermissionPrompt)
            perm.set_choices(
                [
                    ("allow", "Yes, allow Write"),
                    ("always", "Yes, allow all Write this session"),
                    ("deny", "No, deny"),
                ]
            )
            perm.highlighted = 2

        assert snap_compare(PermissionPromptApp(), run_before=setup)


# ── PromptInput snapshots ────────────────────────────────────────────────────


class TestPromptInputSnapshots:
    def test_empty_with_placeholder(self, snap_compare):
        assert snap_compare(PromptInputApp())

    def test_with_text(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            inp = pilot.app.query_one("#input", PromptInput)
            inp.value = "Read my pyproject.toml and summarize it"

        assert snap_compare(PromptInputApp(), run_before=setup)

    def test_with_slash_command(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            inp = pilot.app.query_one("#input", PromptInput)
            inp.value = "/commit"

        assert snap_compare(PromptInputApp(), run_before=setup)


# ── AskUserPrompt snapshots ─────────────────────────────────────────────────


class TestAskUserPromptSnapshots:
    def test_three_choices(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            prompt = pilot.app.query_one("#askuser", AskUserPrompt)
            prompt.set_question(
                "Which approach?",
                [
                    {"label": "Option A", "description": "First approach"},
                    {"label": "Option B", "description": "Second approach"},
                    {"label": "Option C", "description": "Third approach"},
                ],
            )

        assert snap_compare(AskUserPromptApp(), run_before=setup)

    def test_highlighted_second(self, snap_compare):
        async def setup(pilot: Pilot) -> None:
            prompt = pilot.app.query_one("#askuser", AskUserPrompt)
            prompt.set_question(
                "Which library?",
                [
                    {"label": "React", "description": "Popular UI library"},
                    {"label": "Vue", "description": "Progressive framework"},
                ],
            )
            opts = prompt.query_one("#askuser-options")
            opts.highlighted = 1

        assert snap_compare(AskUserPromptApp(), run_before=setup)
