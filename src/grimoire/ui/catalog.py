"""Grimoire Widget Catalog -- interactive Storybook for TUI components.

Run:
    uv run textual run --dev src/grimoire/ui/catalog.py   # with CSS hot-reload
    uv run textual serve src/grimoire/ui/catalog.py       # in browser
    uv run grim-catalog                                    # direct
"""

from __future__ import annotations

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import ContentSwitcher, Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from grimoire.ui.app import (
    PROMPT_SYMBOL,
    AskUserPrompt,
    ChatDisplay,
    CommandDropdown,
    PermissionPrompt,
    PromptInput,
    StreamingIndicator,
)

# ── Story Registry ───────────────────────────────────────────────────────────
# Each story is (id, group, label).

STORIES: list[tuple[str, str, str]] = [
    # ChatDisplay
    ("chat-user-message", "ChatDisplay", "User Message"),
    ("chat-assistant-text", "ChatDisplay", "Assistant Text"),
    ("chat-assistant-multiline", "ChatDisplay", "Assistant (multiline)"),
    ("chat-tool-read", "ChatDisplay", "Tool: Read"),
    ("chat-tool-write", "ChatDisplay", "Tool: Write"),
    ("chat-tool-edit", "ChatDisplay", "Tool: Edit"),
    ("chat-tool-bash", "ChatDisplay", "Tool: Bash"),
    ("chat-tool-bash-long", "ChatDisplay", "Tool: Bash (long output)"),
    ("chat-tool-glob", "ChatDisplay", "Tool: Glob"),
    ("chat-tool-grep", "ChatDisplay", "Tool: Grep"),
    ("chat-tool-error", "ChatDisplay", "Tool: Error"),
    ("chat-info", "ChatDisplay", "Info Message"),
    ("chat-error", "ChatDisplay", "Error Message"),
    ("chat-conversation", "ChatDisplay", "Full Conversation"),
    ("chat-conversation-askuser", "ChatDisplay", "Conversation: AskUser"),
    ("chat-conversation-permission", "ChatDisplay", "Conversation: Permission"),
    ("chat-streaming", "ChatDisplay", "Streaming In Progress"),
    # StreamingIndicator
    ("indicator-thinking", "StreamingIndicator", "Thinking"),
    ("indicator-tool", "StreamingIndicator", "Running Tool"),
    ("indicator-hidden", "StreamingIndicator", "Hidden"),
    # CommandDropdown
    ("dropdown-empty", "CommandDropdown", "Empty"),
    ("dropdown-options", "CommandDropdown", "With Options"),
    ("dropdown-highlighted", "CommandDropdown", "Highlighted Item"),
    # PermissionPrompt
    ("perm-choices", "PermissionPrompt", "3-Choice Prompt"),
    ("perm-highlighted", "PermissionPrompt", "Deny Highlighted"),
    # PromptInput
    ("input-empty", "PromptInput", "Empty (placeholder)"),
    ("input-text", "PromptInput", "With Text"),
    ("input-command", "PromptInput", "Slash Command"),
    # AskUserPrompt
    ("askuser-basic", "AskUserPrompt", "3-Choice Question"),
    ("askuser-highlighted", "AskUserPrompt", "Second Highlighted"),
    ("askuser-other", "AskUserPrompt", "Other (free text)"),
]


# ── Story Setup ──────────────────────────────────────────────────────────────


def setup_story(story_id: str, container: StoryContainer) -> None:
    """Configure a story's widgets after mount."""
    match story_id:
        # ── ChatDisplay ──────────────────────────────────────────
        case "chat-user-message":
            chat = container.query_one(ChatDisplay)
            chat.user_message("Hello, Grimoire!")

        case "chat-assistant-text":
            chat = container.query_one(ChatDisplay)
            chat.assistant_text("Here is my response with **bold** and `code`.")

        case "chat-assistant-multiline":
            chat = container.query_one(ChatDisplay)
            chat.assistant_text("First line.\nSecond line.\n\n- bullet one\n- bullet two")

        case "chat-tool-read":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/project/main.py"},
                "\n".join(f"line {i}" for i in range(1, 6)),
            )

        case "chat-tool-write":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary(
                "Write",
                {"file_path": "/tmp/output.txt", "content": "hello\nworld\n"},
                "File written successfully.",
            )

        case "chat-tool-edit":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary(
                "Edit",
                {"file_path": "/home/user/app.py"},
                "Replaced 3 occurrences",
            )

        case "chat-tool-bash":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary(
                "Bash",
                {"command": "git status"},
                "On branch main\nnothing to commit, working tree clean",
            )

        case "chat-tool-bash-long":
            chat = container.query_one(ChatDisplay)
            lines = [f"output line {i}" for i in range(1, 11)]
            chat.tool_summary("Bash", {"command": "find . -name '*.py'"}, "\n".join(lines))

        case "chat-tool-glob":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary("Glob", {}, "Found 12 files matching **/*.py")

        case "chat-tool-grep":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary("Grep", {}, "3 matches in 2 files for 'TODO'")

        case "chat-tool-error":
            chat = container.query_one(ChatDisplay)
            chat.tool_summary(
                "Bash",
                {"command": "rm -rf /important"},
                "Permission denied: /important",
                is_error=True,
            )

        case "chat-info":
            chat = container.query_one(ChatDisplay)
            chat.info("Press Ctrl+C again to quit.")

        case "chat-error":
            chat = container.query_one(ChatDisplay)
            chat.error("Connection failed: timeout after 30s")

        case "chat-conversation":
            chat = container.query_one(ChatDisplay)
            chat.user_message("Read my config file")
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/.config/app.toml"},
                "key = value\nother = setting\n",
            )
            chat.assistant_text("I read your config. The `key` is set to `value`.")
            chat.user_message("Now update it to use port 8080")
            chat.tool_summary(
                "Edit",
                {"file_path": "/home/user/.config/app.toml"},
                "Updated port setting",
            )
            chat.assistant_text("Done! I changed the port to `8080`.")

        case "chat-conversation-askuser":
            chat = container.query_one(ChatDisplay)
            chat.user_message("Refactor this module")
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/project/utils.py"},
                "\n".join(f"line {i}" for i in range(1, 20)),
            )
            chat.write(Text(""))
            chat.write(Text.from_markup("  [bold]What kind of refactor would you like?[/bold]"))
            # Show the actual AskUser prompt widget
            prompt = container.query_one(AskUserPrompt)
            prompt.set_question(
                "What kind of refactor would you like?",
                [
                    {
                        "label": "Extract helper functions",
                        "description": "Pull repeated logic into helpers",
                    },
                    {"label": "Rename variables", "description": "Improve naming conventions"},
                    {"label": "Split into modules", "description": "Break into separate files"},
                ],
            )

        case "chat-conversation-permission":
            chat = container.query_one(ChatDisplay)
            chat.user_message("Fix the bug in main.py")
            chat.tool_summary(
                "Read",
                {"file_path": "/home/user/project/main.py"},
                "\n".join(f"line {i}" for i in range(1, 15)),
            )
            chat.assistant_text("I found the issue. Let me fix it.")
            chat.write(Text(""))
            chat.write(Text.from_markup("  [dim]/home/user/project/main.py[/]"))
            # Show the actual Permission prompt widget
            perm = container.query_one(PermissionPrompt)
            perm.set_choices(
                [
                    ("allow", "Yes, allow Edit"),
                    ("always", "Yes, allow all Edit this session"),
                    ("deny", "No, deny"),
                ],
            )

        case "chat-streaming":
            chat = container.query_one(ChatDisplay)
            chat.begin_stream()
            chat.update_stream("Partial response being stre")

        # ── StreamingIndicator ───────────────────────────────────
        case "indicator-thinking":
            ind = container.query_one(StreamingIndicator)
            ind.show_streaming()

        case "indicator-tool":
            ind = container.query_one(StreamingIndicator)
            ind.show_streaming(tool_name="Bash")

        case "indicator-hidden":
            ind = container.query_one(StreamingIndicator)
            ind.show_streaming()
            ind.hide()

        # ── CommandDropdown ──────────────────────────────────────
        case "dropdown-empty":
            pass

        case "dropdown-options":
            dd = container.query_one(CommandDropdown)
            dd.add_option(Option("  /help                Show help", id="help"))
            dd.add_option(Option("  /clear               Clear chat", id="clear"))
            dd.add_option(Option("  /commit              Create a commit", id="commit"))
            dd.add_option(Option("  /diff                Show git diff", id="diff"))
            dd.highlighted = 0

        case "dropdown-highlighted":
            dd = container.query_one(CommandDropdown)
            dd.add_option(Option("  /help                Show help", id="help"))
            dd.add_option(Option("  /clear               Clear chat", id="clear"))
            dd.add_option(Option("  /commit              Create a commit", id="commit"))
            dd.highlighted = 1

        # ── PermissionPrompt ─────────────────────────────────────
        case "perm-choices":
            perm = container.query_one(PermissionPrompt)
            perm.set_choices(
                [
                    ("allow", "Yes, allow Bash"),
                    ("always", "Yes, allow all Bash this session"),
                    ("deny", "No, deny"),
                ]
            )

        case "perm-highlighted":
            perm = container.query_one(PermissionPrompt)
            perm.set_choices(
                [
                    ("allow", "Yes, allow Write"),
                    ("always", "Yes, allow all Write this session"),
                    ("deny", "No, deny"),
                ]
            )
            perm.highlighted = 2

        # ── PromptInput ──────────────────────────────────────────
        case "input-empty":
            pass

        case "input-text":
            inp = container.query_one(PromptInput)
            inp.value = "Read my pyproject.toml and summarize it"

        case "input-command":
            inp = container.query_one(PromptInput)
            inp.value = "/commit"

        # ── AskUserPrompt ────────────────────────────────────────
        case "askuser-basic":
            prompt = container.query_one(AskUserPrompt)
            prompt.set_question(
                "Which approach?",
                [
                    {"label": "Option A", "description": "First approach"},
                    {"label": "Option B", "description": "Second approach"},
                    {"label": "Option C", "description": "Third approach"},
                ],
            )

        case "askuser-highlighted":
            prompt = container.query_one(AskUserPrompt)
            prompt.set_question(
                "Which library?",
                [
                    {"label": "React", "description": "Popular UI library"},
                    {"label": "Vue", "description": "Progressive framework"},
                ],
            )
            opts = prompt.query_one("#askuser-options")
            opts.highlighted = 1

        case "askuser-other":
            prompt = container.query_one(AskUserPrompt)
            prompt.set_question(
                "What would you like to do?",
                [
                    {"label": "Option A", "description": "First choice"},
                    {"label": "Option B", "description": "Second choice"},
                ],
            )
            # Simulate inline freetext mode on the Other row
            prompt._in_freetext = True
            prompt._freetext_buffer = "I have a different idea..."
            prompt._refresh_other_label()


def _make_widget(story_id: str) -> list:
    """Return the widget(s) to mount for a given story."""
    if story_id == "chat-conversation-askuser":
        return [
            ChatDisplay(highlight=True, markup=True, wrap=True),
            AskUserPrompt(),
        ]
    elif story_id == "chat-conversation-permission":
        return [
            ChatDisplay(highlight=True, markup=True, wrap=True),
            PermissionPrompt(),
        ]
    elif story_id.startswith("chat-"):
        return [ChatDisplay(highlight=True, markup=True, wrap=True)]
    elif story_id.startswith("indicator-"):
        return [StreamingIndicator()]
    elif story_id.startswith("dropdown-"):
        return [CommandDropdown()]
    elif story_id.startswith("perm-"):
        return [PermissionPrompt()]
    elif story_id.startswith("input-"):
        return [PromptInput(placeholder=f" {PROMPT_SYMBOL} Type a message... (/ for commands)")]
    elif story_id.startswith("askuser-"):
        return [AskUserPrompt()]
    return [Static("Unknown story")]


# ── Widgets ──────────────────────────────────────────────────────────────────


class StoryContainer(VerticalScroll):
    """Wrapper that holds a single story's widget(s)."""

    DEFAULT_CSS = """
    StoryContainer {
        padding: 1 2;
    }
    """


# ── Catalog App ──────────────────────────────────────────────────────────────


class CatalogApp(App):
    """Interactive catalog of Grimoire UI widgets."""

    TITLE = "Grimoire Widget Catalog"

    CSS = """
    Screen {
        background: $surface;
    }

    #main-layout {
        layout: horizontal;
    }

    #sidebar {
        width: 35;
        height: 100%;
        dock: left;
        border-right: solid rgb(60,60,60);
    }

    #sidebar-title {
        height: 3;
        content-align: center middle;
        text-style: bold;
        color: rgb(180,130,255);
        border-bottom: solid rgb(60,60,60);
    }

    #story-list {
        height: 1fr;
        scrollbar-size: 1 1;
    }

    #story-list > .option-list--option-highlighted {
        background: rgb(50,50,65);
    }

    #content-area {
        width: 1fr;
        height: 100%;
    }

    #story-title {
        height: 3;
        content-align: left middle;
        padding: 0 2;
        text-style: bold;
        color: rgb(200,200,200);
        border-bottom: solid rgb(60,60,60);
    }

    ContentSwitcher {
        height: 1fr;
    }

    StoryContainer {
        height: 1fr;
    }

    /* Override widget display defaults for catalog visibility */
    StoryContainer CommandDropdown {
        display: block;
        height: auto;
        max-height: 10;
        margin: 0;
    }

    StoryContainer PermissionPrompt {
        display: block;
        height: auto;
        max-height: 10;
        margin: 0;
    }

    StoryContainer AskUserPrompt {
        display: block;
        height: auto;
        max-height: 12;
        margin: 0;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("ctrl+c", "quit", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="main-layout"):
            with Vertical(id="sidebar"):
                yield Static("Widget Catalog", id="sidebar-title")
                story_list = OptionList(id="story-list")
                current_group = None
                for story_id, group, label in STORIES:
                    if group != current_group:
                        if current_group is not None:
                            story_list.add_option(None)  # separator
                        story_list.add_option(Option(f" [{group}]", disabled=True))
                        current_group = group
                    story_list.add_option(Option(f"   {label}", id=story_id))
                yield story_list

            with Vertical(id="content-area"):
                yield Static("Select a story", id="story-title")
                with ContentSwitcher(id="switcher"):
                    for story_id, _group, _label in STORIES:
                        yield StoryContainer(id=f"story-{story_id}")

        yield Footer()

    def on_mount(self) -> None:
        """Mount widgets into each story container and run setup."""
        for story_id, _group, _label in STORIES:
            container = self.query_one(f"#story-{story_id}", StoryContainer)
            for widget in _make_widget(story_id):
                container.mount(widget)

        # Defer setup to next frame so compound widgets (AskUserPrompt) have
        # their children composed before we call set_question() etc.
        self.call_after_refresh(self._setup_all_stories)

    def _setup_all_stories(self) -> None:
        for story_id, _group, _label in STORIES:
            container = self.query_one(f"#story-{story_id}", StoryContainer)
            setup_story(story_id, container)

        # Select first non-disabled option
        story_list = self.query_one("#story-list", OptionList)
        for i in range(story_list.option_count):
            opt = story_list.get_option_at_index(i)
            if opt.id is not None:
                story_list.highlighted = i
                self._select_story(opt.id)
                break

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        # Only respond to the sidebar, not CommandDropdown/PermissionPrompt inside stories
        if event.option_list.id == "story-list" and event.option.id:
            self._select_story(event.option.id)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "story-list" and event.option.id:
            self._select_story(event.option.id)

    def _select_story(self, story_id: str) -> None:
        for sid, group, label in STORIES:
            if sid == story_id:
                title = self.query_one("#story-title", Static)
                title.update(f"{group} / {label}")
                break

        switcher = self.query_one("#switcher", ContentSwitcher)
        switcher.current = f"story-{story_id}"

    def action_quit(self) -> None:
        self.exit()


def main():
    """Entry point for the catalog app."""
    app = CatalogApp()
    app.run(mouse=False)


if __name__ == "__main__":
    main()
