"""Grimoire Textual TUI application — styled after Claude Code."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from rich.markdown import Markdown
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.geometry import Size
from textual.message import Message as TextualMessage
from textual.widgets import Input, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from grimoire.constants.identity import PRODUCT_NAME
from grimoire.core.message import (
    Message,
    create_user_message,
)
from grimoire.core.query import QueryParams, query
from grimoire.core.tool import ToolRegistry, ToolUseContext

if TYPE_CHECKING:
    from grimoire.providers.base import LLMProvider

# Visual characters matching Claude Code
PROMPT_SYMBOL = "❯"
ASSISTANT_DOT = "●"
RESPONSE_GUTTER = "⎿"


# ── Chat Display ──────────────────────────────────────────────────────────────


class ChatDisplay(RichLog):
    """Scrollable chat message display with auto-follow."""

    DEFAULT_CSS = """
    ChatDisplay {
        height: 1fr;
        padding: 0 1;
        scrollbar-size: 1 1;
        scrollbar-color: rgb(80,80,80);
        scrollbar-color-active: rgb(120,120,120);
        scrollbar-color-hover: rgb(100,100,100);
    }
    """

    BINDINGS = [
        Binding("pageup", "page_up", "Page Up", show=False),
        Binding("pagedown", "page_down", "Page Down", show=False),
        Binding("home", "scroll_home", "Top", show=False),
        Binding("end", "scroll_end", "Bottom", show=False),
    ]

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._auto_follow = True
        self._stream_marker: int | None = None  # line index where streaming started

    def write(self, *args: Any, **kwargs: Any) -> Any:
        """Write content and auto-scroll to bottom if following."""
        result = super().write(*args, **kwargs)
        if self._auto_follow:
            self.scroll_end(animate=False)
        return result

    def begin_stream(self) -> None:
        """Mark the current position for streaming updates."""
        self.write(Text(""))
        self._stream_marker = len(self.lines)

    def update_stream(self, text: str) -> None:
        """Replace everything after the stream marker with new content."""
        if self._stream_marker is not None:
            del self.lines[self._stream_marker :]
            self._line_cache.clear()
            self.virtual_size = Size(self.virtual_size.width, len(self.lines))
        # Prepend ● to the first line
        self.write(Markdown(f"**{ASSISTANT_DOT}** {text.strip()}"))

    def end_stream(self) -> None:
        """Finalize streaming — content is already in place."""
        self._stream_marker = None

    def action_page_up(self) -> None:
        self._auto_follow = False
        half = self.size.height // 2
        self.scroll_relative(y=-half, animate=False)

    def action_page_down(self) -> None:
        half = self.size.height // 2
        self.scroll_relative(y=half, animate=False)
        # Re-enable auto-follow if we're at the bottom
        if self.scroll_offset.y >= self.max_scroll_y:
            self._auto_follow = True

    def action_scroll_home(self) -> None:
        self._auto_follow = False
        super().scroll_home(animate=False)

    def action_scroll_end(self) -> None:
        self._auto_follow = True
        super().scroll_end(animate=False)

    def user_message(self, text: str) -> None:
        self.write(Text(""))
        self.write(Text.from_markup(f"[on rgb(55,55,55)] {PROMPT_SYMBOL} {text} [/]"))

    def assistant_text(self, text: str) -> None:
        self.write(Text(""))
        # Prefix the first line with ● so dot and text appear on the same line
        lines = text.split("\n", 1)
        first_line = lines[0] if lines else ""
        rest = lines[1] if len(lines) > 1 else ""
        self.write(Markdown(f"**{ASSISTANT_DOT}** {first_line}"))
        if rest:
            self.write(Markdown(rest))

    def tool_summary(
        self,
        tool_name: str,
        tool_input: dict[str, Any] | None,
        result_content: str,
        is_error: bool = False,
    ) -> None:
        """Render a smart one-line tool summary, Claude Code style."""
        status_color = "rgb(255,107,128)" if is_error else "rgb(78,186,101)"
        status_icon = "●"
        inp = tool_input or {}
        result_lines = result_content.strip().split("\n") if result_content else []

        match tool_name:
            case "Read":
                path = inp.get("file_path", "file")
                # Shorten to filename
                short = path.rsplit("/", 1)[-1] if "/" in path else path
                n = len(result_lines)
                summary = f"Read {short} ({n} lines)"

            case "Write":
                path = inp.get("file_path", "file")
                short = path.rsplit("/", 1)[-1] if "/" in path else path
                content = inp.get("content", "")
                n = content.count("\n") + 1
                summary = f"Wrote to {short} ({n} lines)"

            case "Edit":
                path = inp.get("file_path", "file")
                short = path.rsplit("/", 1)[-1] if "/" in path else path
                summary = f"Update({short})"
                # Add result detail if available
                if result_content and not is_error:
                    summary += f" — {result_content.split(chr(10))[0]}"

            case "Bash":
                cmd = inp.get("command", "")
                if len(cmd) > 60:
                    cmd = cmd[:57] + "..."
                summary = f"Ran `{cmd}`"

            case "Glob":
                first_line = result_lines[0] if result_lines else ""
                summary = first_line if first_line else "Glob search"

            case "Grep":
                first_line = result_lines[0] if result_lines else ""
                summary = first_line if first_line else "Grep search"

            case _:
                summary = tool_name

        self.write(Text.from_markup(f"  [{status_color}]{status_icon}[/] [bold]{summary}[/bold]"))

        # For errors, show the full error detail
        if is_error and result_content.strip():
            for line in result_lines[:5]:
                display = line[:120] + "..." if len(line) > 120 else line
                self.write(Text.from_markup(f"  [dim]{RESPONSE_GUTTER} {display}[/dim]"))

        # For bash, show a few lines of output
        elif tool_name == "Bash" and result_content.strip() and not is_error:
            for line in result_lines[:4]:
                display = line[:120] + "..." if len(line) > 120 else line
                self.write(Text.from_markup(f"  [dim]{RESPONSE_GUTTER} {display}[/dim]"))
            if len(result_lines) > 4:
                self.write(
                    Text.from_markup(
                        f"  [dim]{RESPONSE_GUTTER} ... ({len(result_lines) - 4} more lines)[/dim]"
                    )
                )

    def info(self, text: str) -> None:
        self.write(Text.from_markup(f"[dim]{text}[/dim]"))

    def error(self, text: str) -> None:
        self.write(Text.from_markup(f"[rgb(255,107,128)]{text}[/]"))

    def _text(self, text: str, markup: bool = False) -> Text:
        if markup:
            return Text.from_markup(text)
        return Text(text)


# ── Streaming Indicator ───────────────────────────────────────────────────────


class StreamingIndicator(Static):
    DEFAULT_CSS = """
    StreamingIndicator {
        height: auto;
        max-height: 30%;
        color: $text-muted;
        padding: 0 2;
        overflow-y: auto;
    }
    """

    def show_streaming(self, tool_name: str | None = None) -> None:
        if tool_name:
            self.update(f"  Running {tool_name}...")
        else:
            self.update(f"  {ASSISTANT_DOT} Thinking...")
        self.display = True

    def hide(self) -> None:
        self.update("")
        self.display = False


# ── Command Dropdown ──────────────────────────────────────────────────────────


class CommandDropdown(OptionList):
    """Dropdown list of matching commands, shown below the input border."""

    DEFAULT_CSS = """
    CommandDropdown {
        dock: bottom;
        height: auto;
        max-height: 6;
        margin: 0 2 1 2;
        padding: 0;
        border: none;
        background: transparent;
        display: none;
        scrollbar-size: 0 0;
    }

    CommandDropdown > .option-list--option-highlighted {
        background: rgb(50,50,65);
    }

    CommandDropdown > .option-list--option {
        padding: 0;
    }
    """

    class CommandSelected(TextualMessage):
        """Posted when a command is selected from the dropdown."""

        def __init__(self, command_name: str) -> None:
            super().__init__()
            self.command_name = command_name

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """When an option is selected, post our custom message."""
        # The option id is the command name
        if event.option.id:
            self.post_message(self.CommandSelected(event.option.id))


# ── Permission Prompt ─────────────────────────────────────────────────────────


class PermissionPrompt(OptionList):
    """Replaces the input box when a tool needs permission approval."""

    DEFAULT_CSS = """
    PermissionPrompt {
        margin: 0 0 1 0;
        border-top: solid rgb(136,136,136);
        border-bottom: none;
        border-left: none;
        border-right: none;
        padding: 0 1;
        height: auto;
        max-height: 7;
        background: transparent;
        display: none;
        scrollbar-size: 0 0;
    }

    PermissionPrompt:focus {
        border-top: solid rgb(200,200,200);
    }

    PermissionPrompt > .option-list--option-highlighted {
        background: rgb(50,50,65);
    }

    PermissionPrompt > .option-list--option {
        padding: 0;
    }
    """

    class PermissionChosen(TextualMessage):
        def __init__(self, choice: str) -> None:
            super().__init__()
            self.choice = choice

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._options_data: list[tuple[str, str]] = []

    def set_choices(self, choices: list[tuple[str, str]]) -> None:
        """Set the permission choices. Each is (id, label_text)."""
        self._options_data = choices
        self.clear_options()
        for i, (opt_id, label) in enumerate(choices):
            self.add_option(Option(f"  {PROMPT_SYMBOL} {i + 1}. {label}", id=opt_id))
        self.highlighted = 0

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.post_message(self.PermissionChosen(event.option.id))

    def select_by_number(self, num: int) -> None:
        """Select an option by its 1-based number."""
        if 1 <= num <= len(self._options_data):
            opt_id = self._options_data[num - 1][0]
            self.post_message(self.PermissionChosen(opt_id))


# ── Prompt Input ──────────────────────────────────────────────────────────────


class PromptInput(Input):
    DEFAULT_CSS = """
    PromptInput {
        margin: 0 0 1 0;
        border: round rgb(136,136,136);
        padding: 0 1;
        height: 3;
    }

    PromptInput:focus {
        border: round rgb(200,200,200);
    }
    """


# ── Main App ─────────────────────────────────────────────────────────────────


class GrimoireApp(App):
    """The main Grimoire TUI application."""

    TITLE = PRODUCT_NAME

    CSS = """
    Screen {
        background: $surface;
        layout: vertical;
    }

    #title-bar {
        dock: top;
        height: 1;
        background: rgb(30,30,30);
        color: rgb(180,180,180);
        text-style: bold;
        padding: 0 1;
    }

    #status-bar {
        dock: bottom;
        height: 1;
        background: rgb(30,30,30);
        color: rgb(120,120,120);
        padding: 0 1;
    }
    """

    BINDINGS = [
        Binding("ctrl+c", "maybe_quit", "Quit (2x)", priority=True),
        Binding("ctrl+l", "clear", "Clear"),
        Binding("shift+tab", "cycle_mode", "Cycle mode", priority=True),
        Binding("pageup", "scroll_up", "Scroll up", show=False, priority=True),
        Binding("pagedown", "scroll_down", "Scroll down", show=False, priority=True),
        Binding("ctrl+u", "scroll_up", "Scroll up", show=False, priority=True),
        Binding("ctrl+d", "scroll_down", "Scroll down", show=False, priority=True),
    ]

    DOUBLE_CTRL_C_WINDOW = 1.5

    def __init__(
        self,
        provider: LLMProvider,
        tools: ToolRegistry,
        system_prompt: str | list[str],
        cwd: str,
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self.provider = provider
        self.tools = tools
        self.system_prompt = system_prompt
        self.cwd = cwd
        self.messages: list[Message] = []
        self._streaming = False
        self._last_ctrl_c: float = 0.0

        # Permission mode
        from grimoire.core.permission import PermissionMode

        self.permission_mode = PermissionMode.DEFAULT

        # Session persistence
        from grimoire.utils.session import get_session_dir, new_session_id

        self.session_dir = get_session_dir(cwd)
        self.session_id = new_session_id()
        self._saved_msg_count = 0  # track how many messages we've saved

        from grimoire.commands import create_command_registry

        self.command_registry = create_command_registry()

        # Build the full command list (built-in + registry)
        self._all_commands: list[tuple[str, str]] = [
            ("help", "Show this help"),
            ("clear", "Clear chat"),
            ("login", "Authenticate via OAuth"),
            ("logout", "Clear credentials"),
            ("status", "Auth status"),
            ("exit", "Quit Grimoire"),
        ]
        for cmd in self.command_registry.all():
            self._all_commands.append((cmd.name, cmd.description))
        self._all_commands.sort(key=lambda c: c[0])

    def compose(self) -> ComposeResult:
        yield Static(f" {PRODUCT_NAME}", id="title-bar")
        yield ChatDisplay(id="chat", highlight=True, markup=True, wrap=True)
        yield StreamingIndicator(id="indicator")
        yield CommandDropdown(id="cmd-dropdown")
        yield PermissionPrompt(id="perm-prompt")
        yield PromptInput(
            placeholder=f" {PROMPT_SYMBOL} Type a message... (/ for commands)", id="input"
        )
        yield Static(
            f" {self.provider.model}  {RESPONSE_GUTTER}  {self.permission_mode.value}  {RESPONSE_GUTTER}  {self.cwd}",
            id="status-bar",
        )

    def on_mount(self) -> None:
        from grimoire.ui.mascot import render_cat_colored

        chat = self.query_one("#chat", ChatDisplay)
        cat_lines = render_cat_colored()

        title_lines = [
            f"[bold rgb(180,130,255)]{PRODUCT_NAME}[/] [dim]v0.1.0[/dim]",
            "[dim]Your AI coding spellbook.[/dim]",
            "[dim]Type a message to begin.[/dim]",
            "",
        ]

        chat.write(Text(""))
        max_lines = max(len(cat_lines), len(title_lines))
        for i in range(max_lines):
            cat_part = cat_lines[i] if i < len(cat_lines) else "           "
            title_part = title_lines[i] if i < len(title_lines) else ""
            if title_part:
                chat.write(Text.from_markup(f"  {cat_part}   {title_part}"))
            else:
                chat.write(Text.from_markup(f"  {cat_part}"))
        chat.write(Text(""))

        self.query_one("#indicator", StreamingIndicator).hide()
        self.query_one("#input", PromptInput).focus()

    # ── Input change → show/hide dropdown ─────────────────────────────────

    @on(Input.Changed, "#input")
    def on_input_changed(self, event: Input.Changed) -> None:
        """Show command dropdown when input starts with /, filter as user types."""
        dropdown = self.query_one("#cmd-dropdown", CommandDropdown)
        text = event.value

        if text.startswith("/") and len(text) >= 1:
            # Extract the partial command name (everything after /)
            partial = text[1:].lower().split()[0] if len(text) > 1 else ""

            # Filter matching commands
            matches = [
                (name, desc)
                for name, desc in self._all_commands
                if partial == "" or name.startswith(partial)
            ]

            if matches:
                dropdown.clear_options()
                for name, desc in matches:
                    # Format: /command    Description
                    label = f"  /{name:<20s} {desc}"
                    dropdown.add_option(Option(label, id=name))
                dropdown.display = True
                # Highlight first option
                if dropdown.option_count > 0:
                    dropdown.highlighted = 0
            else:
                dropdown.display = False
        else:
            dropdown.display = False

    # ── Keyboard navigation for dropdown ──────────────────────────────────

    def on_key(self, event: Any) -> None:
        """Handle keys for dropdown navigation and permission prompts."""
        # Permission prompt — handle number keys and escape
        if getattr(self, "_waiting_permission", False):
            perm_prompt = self.query_one("#perm-prompt", PermissionPrompt)
            if event.key in ("1", "2", "3", "4", "5", "6", "7", "8", "9"):
                event.prevent_default()
                event.stop()
                perm_prompt.select_by_number(int(event.key))
            elif event.key == "escape":
                event.prevent_default()
                event.stop()
                self._permission_response = "deny"
                self._permission_event.set()
            return

        dropdown = self.query_one("#cmd-dropdown", CommandDropdown)

        if not dropdown.display:
            return

        if event.key == "down":
            event.prevent_default()
            event.stop()
            if (
                dropdown.highlighted is not None
                and dropdown.highlighted < dropdown.option_count - 1
            ):
                dropdown.highlighted += 1
            elif dropdown.option_count > 0:
                dropdown.highlighted = 0

        elif event.key == "up":
            event.prevent_default()
            event.stop()
            if dropdown.highlighted is not None and dropdown.highlighted > 0:
                dropdown.highlighted -= 1

        elif event.key == "tab":
            # Tab fills the input but doesn't submit
            event.prevent_default()
            event.stop()
            self._fill_from_dropdown()
            dropdown.display = False

        elif event.key == "enter":
            # Enter: grab the command, hide dropdown, clear input, run it directly
            event.prevent_default()
            event.stop()
            cmd_name = None
            if dropdown.highlighted is not None and dropdown.option_count > 0:
                option = dropdown.get_option_at_index(dropdown.highlighted)
                cmd_name = option.id
            dropdown.display = False
            if cmd_name:
                input_widget = self.query_one("#input", PromptInput)
                # Use the full input text (preserves arguments like "/resume 0f89")
                full_text = input_widget.value.strip()
                input_widget.value = ""
                self.run_worker(
                    self._handle_command(full_text if full_text.startswith("/") else f"/{cmd_name}")
                )

        elif event.key == "escape":
            dropdown.display = False

    def _fill_from_dropdown(self) -> None:
        """Fill the input with the currently highlighted dropdown option."""
        dropdown = self.query_one("#cmd-dropdown", CommandDropdown)
        if dropdown.highlighted is not None and dropdown.option_count > 0:
            option = dropdown.get_option_at_index(dropdown.highlighted)
            if option.id:
                input_widget = self.query_one("#input", PromptInput)
                input_widget.value = f"/{option.id}"
                input_widget.cursor_position = len(input_widget.value)

    # ── Command selected from dropdown ────────────────────────────────────

    @on(CommandDropdown.CommandSelected)
    def on_command_selected(self, event: CommandDropdown.CommandSelected) -> None:
        """Fill the input with the selected command."""
        input_widget = self.query_one("#input", PromptInput)
        input_widget.value = f"/{event.command_name} "
        input_widget.cursor_position = len(input_widget.value)
        self.query_one("#cmd-dropdown", CommandDropdown).display = False
        input_widget.focus()

    # ── Permission selection ─────────────────────────────────────────────

    @on(PermissionPrompt.PermissionChosen)
    def on_permission_chosen(self, event: PermissionPrompt.PermissionChosen) -> None:
        """Handle permission prompt selection."""
        if getattr(self, "_waiting_permission", False):
            self._permission_response = event.choice
            self._permission_event.set()

    # ── Submit ────────────────────────────────────────────────────────────

    @on(Input.Submitted, "#input")
    async def handle_input(self, event: Input.Submitted) -> None:

        # Hide dropdown on submit
        self.query_one("#cmd-dropdown", CommandDropdown).display = False

        user_text = event.value.strip()
        if not user_text:
            return

        input_widget = self.query_one("#input", PromptInput)
        input_widget.value = ""

        if user_text.startswith("/"):
            await self._handle_command(user_text)
            return

        chat = self.query_one("#chat", ChatDisplay)
        chat.user_message(user_text)

        user_msg = create_user_message(user_text)
        self.messages.append(user_msg)
        self._save_new_messages()

        self._run_query()

    # ── Ctrl+C ────────────────────────────────────────────────────────────

    def action_maybe_quit(self) -> None:
        now = time.monotonic()
        if now - self._last_ctrl_c < self.DOUBLE_CTRL_C_WINDOW:
            self.exit()
        else:
            self._last_ctrl_c = now
            chat = self.query_one("#chat", ChatDisplay)
            chat.info("Press Ctrl+C again to quit.")

    # ── Scroll actions (delegated to chat widget) ──────────────────────────

    def action_scroll_up(self) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        chat.action_page_up()

    def action_scroll_down(self) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        chat.action_page_down()

    # ── Mode cycling ──────────────────────────────────────────────────────

    def action_cycle_mode(self) -> None:
        """Cycle through permission modes: default → plan → auto → default."""
        from grimoire.core.permission import PermissionMode

        cycle = [PermissionMode.DEFAULT, PermissionMode.PLAN, PermissionMode.AUTO]
        current_idx = cycle.index(self.permission_mode)
        new_mode = cycle[(current_idx + 1) % len(cycle)]

        chat = self.query_one("#chat", ChatDisplay)

        # Track pre-plan mode for restoring later
        if new_mode == PermissionMode.PLAN:
            self._pre_plan_mode = self.permission_mode

        self.permission_mode = new_mode
        self._update_status_bar()

        mode = new_mode.value
        mode_desc = {
            "default": "ask before write operations",
            "plan": "read-only, plan file only",
            "auto": "all operations allowed",
        }
        chat.info(f"Mode: {mode} ({mode_desc[mode]})")

        # Show plan file path when entering plan mode
        if new_mode == PermissionMode.PLAN:
            from grimoire.utils.plans import get_plan_file_path

            plan_path = get_plan_file_path(self.session_id)
            chat.info(f"  Plan file: {plan_path}")

    def _update_status_bar(self) -> None:
        """Refresh the status bar with current model and mode."""
        mode = self.permission_mode.value
        mode_colors = {
            "default": "rgb(136,136,136)",
            "plan": "rgb(100,180,255)",
            "auto": "rgb(78,186,101)",
        }
        color = mode_colors.get(mode, "rgb(136,136,136)")
        status = self.query_one("#status-bar", Static)
        status.update(
            f" {self.provider.model}  {RESPONSE_GUTTER}  [{color}]{mode}[/]  {RESPONSE_GUTTER}  {self.cwd}"
        )

    # ── Query loop ────────────────────────────────────────────────────────

    @work(exclusive=True)
    async def _run_query(self) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        indicator = self.query_one("#indicator", StreamingIndicator)

        self._streaming = True
        indicator.show_streaming()

        streaming_started = False

        async def permission_callback(tool: Any, tool_input: Any) -> Any:
            """Prompt the user — swap input box for permission selector."""
            import asyncio as _aio

            from grimoire.core.tool import PermissionResult

            # Honor "always allow" from earlier in this session
            if hasattr(self, "_always_allow") and tool.name in self._always_allow:
                return PermissionResult(allowed=True)

            tool_name = tool.name
            detail = ""
            if hasattr(tool_input, "command"):
                detail = tool_input.command
            elif hasattr(tool_input, "file_path"):
                detail = tool_input.file_path

            # Show context in chat
            if detail:
                chat.write(chat._text(""))
                chat.write(chat._text(f"  [dim]{detail}[/]", markup=True))

            # Hide the input, show the permission prompt in its place
            input_widget = self.query_one("#input", PromptInput)
            perm_prompt = self.query_one("#perm-prompt", PermissionPrompt)

            input_widget.display = False
            perm_prompt.set_choices(
                [
                    ("allow", f"Yes, allow {tool_name}"),
                    ("always", f"Yes, allow all {tool_name} this session"),
                    ("deny", "No, deny"),
                ]
            )
            perm_prompt.display = True
            perm_prompt.focus()

            # Wait for selection
            self._permission_response: str | None = None
            self._permission_event = _aio.Event()
            self._waiting_permission = True

            await self._permission_event.wait()
            self._waiting_permission = False

            # Restore: hide permission prompt, show input
            perm_prompt.display = False
            input_widget.display = True
            input_widget.focus()

            response = self._permission_response

            if response == "always":
                if not hasattr(self, "_always_allow"):
                    self._always_allow: set[str] = set()
                self._always_allow.add(tool_name)
                chat.info(f"  Always allowing {tool_name} this session.")
                return PermissionResult(allowed=True)
            elif response == "allow":
                return PermissionResult(allowed=True)
            else:
                chat.info("  Denied.")
                return PermissionResult(allowed=False, reason="User denied permission")

        context = ToolUseContext(
            cwd=self.cwd,
            permission_mode=self.permission_mode,
            permission_callback=permission_callback,
            session_id=self.session_id,
        )

        # Build system prompt — inject plan mode instructions if active
        from grimoire.core.permission import PermissionMode

        system_prompt = list(self.system_prompt)
        if self.permission_mode == PermissionMode.PLAN:
            from grimoire.constants.prompts import get_plan_mode_instructions
            from grimoire.utils.plans import get_plan, get_plan_file_path

            plan_path = get_plan_file_path(self.session_id)
            plan_exists = get_plan(self.session_id) is not None
            system_prompt.append(get_plan_mode_instructions(plan_path, plan_exists))

        params = QueryParams(
            messages=list(self.messages),
            system_prompt=system_prompt,
            tools=self.tools,
            provider=self.provider,
            context=context,
        )

        text_buffer: list[str] = []
        pending_reads: list[str] = []  # batch consecutive Read results

        def _flush_text() -> None:
            """Finalize streaming text in the chat log."""
            nonlocal text_buffer
            if text_buffer:
                full = "".join(text_buffer)
                if full.strip():
                    # Replace the streaming preview with final Markdown
                    chat.update_stream(full)
                chat.end_stream()
                text_buffer = []
            indicator.hide()

        def _flush_reads() -> None:
            """Flush batched Read results as a single summary line."""
            nonlocal pending_reads
            if not pending_reads:
                return
            if len(pending_reads) == 1:
                chat.write(
                    Text.from_markup(
                        f"  [rgb(78,186,101)]●[/] [bold]Read {pending_reads[0]}[/bold]"
                    )
                )
            else:
                chat.write(
                    Text.from_markup(
                        f"  [rgb(78,186,101)]●[/] [bold]Read {len(pending_reads)} files[/bold]"
                    )
                )
            pending_reads = []

        try:
            async for event in query(params):
                match event.type:
                    case "stream":
                        if event.stream_event and event.stream_event.type == "text_delta":
                            _flush_reads()  # only flush reads when actual text arrives
                            text = event.stream_event.text or ""
                            if not streaming_started:
                                streaming_started = True
                                indicator.hide()
                                chat.begin_stream()
                            text_buffer.append(text)
                            # Live Markdown update directly in chat
                            chat.update_stream("".join(text_buffer))

                    case "tool_result":
                        _flush_text()
                        streaming_started = False

                        tool_name = event.tool_name or "unknown"
                        indicator.show_streaming(tool_name)

                        if event.tool_result:
                            # Batch consecutive Read results
                            if tool_name == "Read" and not event.tool_result.is_error:
                                inp = event.tool_input or {}
                                path = inp.get("file_path", "file")
                                short = path.rsplit("/", 1)[-1] if "/" in path else path
                                n = len(event.tool_result.content.strip().split("\n"))
                                pending_reads.append(f"{short} ({n} lines)")
                            else:
                                _flush_reads()  # flush any pending reads first
                                chat.tool_summary(
                                    tool_name,
                                    event.tool_input,
                                    event.tool_result.content,
                                    event.tool_result.is_error,
                                )

                        indicator.show_streaming()

                    case "turn_complete":
                        _flush_text()
                        streaming_started = False
                        indicator.show_streaming()

                    case "done":
                        _flush_reads()
                        _flush_text()
                        if event.all_messages is not None:
                            self.messages = event.all_messages
                            self._save_new_messages()

        except Exception as e:
            chat.error(f"Error: {e}")

        finally:
            self._streaming = False
            indicator.hide()
            self.query_one("#input", PromptInput).focus()

    def _save_new_messages(self) -> None:
        """Save any new messages since last save."""
        from grimoire.utils.session import save_message

        new_messages = self.messages[self._saved_msg_count :]
        for msg in new_messages:
            save_message(self.session_dir, self.session_id, msg)
        self._saved_msg_count = len(self.messages)

    # ── Command dispatch ──────────────────────────────────────────────────

    async def _handle_command(self, command: str) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        stripped = command.lstrip("/").strip()
        if not stripped:
            return  # Just "/" with nothing after it
        parts = stripped.split(maxsplit=1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        # Built-in commands
        match cmd:
            case "help":
                chat.write(Text(""))
                lines = ["[bold]Commands:[/bold]"]
                for name, desc in self._all_commands:
                    padded_name = f"/{name}"
                    lines.append(f"  [bold]{padded_name:<22s}[/]{desc}")
                chat.write(Text.from_markup("\n".join(lines)))
                return
            case "clear":
                self.action_clear()
                return
            case "login":
                await self._handle_login_command()
                return
            case "logout":
                from grimoire.services.oauth import clear_tokens, load_tokens

                if load_tokens():
                    clear_tokens()
                    chat.info("Logged out. Credentials cleared.")
                else:
                    chat.info("No stored credentials found.")
                return
            case "status":
                from grimoire.services.oauth import get_auth_status

                auth = get_auth_status()
                if auth["authenticated"]:
                    info_parts = [f"Method: {auth['method']}"]
                    if auth.get("email"):
                        info_parts.append(f"Account: {auth['email']}")
                    if auth.get("subscription"):
                        info_parts.append(f"Plan: {auth['subscription']}")
                    chat.write(
                        Text.from_markup(
                            f"  [rgb(78,186,101)]Authenticated[/] — {' | '.join(info_parts)}"
                        )
                    )
                else:
                    chat.error("  Not authenticated — use /login or set ANTHROPIC_API_KEY")
                return
            case "exit" | "quit":
                self.exit()
                return

        # Registry commands
        registered = self.command_registry.get(cmd)
        if registered:
            try:
                await registered.handler(args, chat, self)
            except Exception as e:
                chat.error(f"Command /{cmd} failed: {e}")
        else:
            chat.error(f"  Unknown command: /{cmd}")

    async def _handle_login_command(self) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        chat.info("Starting OAuth login...")

        try:
            from grimoire.services.oauth import login

            tokens = await login()
            msg = "Login successful!"
            if tokens.account_email:
                msg += f" ({tokens.account_email})"
            chat.write(Text.from_markup(f"  [rgb(78,186,101)]{msg}[/]"))
        except TimeoutError:
            chat.error("Login timed out. Try again.")
        except Exception as e:
            chat.error(f"Login failed: {e}")

    def action_clear(self) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        chat.clear()
        chat.info("Chat cleared.")
