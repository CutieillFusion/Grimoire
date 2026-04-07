"""Grimoire Textual TUI application — styled after Claude Code."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from rich.markdown import Markdown
from rich.table import Table
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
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
from grimoire.ui.gradient_border import GradientBorderBottom, GradientBorderTop

if TYPE_CHECKING:
    from grimoire.providers.base import LLMProvider

# Visual characters matching Claude Code
PROMPT_SYMBOL = "❯"
ASSISTANT_DOT = "●"
RESPONSE_GUTTER = "⎿"

# Permission mode display config
MODE_DESCRIPTIONS = {
    "default": "ask before write operations",
    "accept edits": "auto-approve file edits",
    "plan": "read-only, plan file only",
    "pair": "read-only investigation",
    "auto": "all operations allowed",
}
MODE_COLORS = {
    "default": "rgb(136,136,136)",
    "accept edits": "rgb(78,186,101)",
    "plan": "rgb(100,180,255)",
    "pair": "rgb(180,130,255)",
    "auto": "rgb(255,180,50)",
}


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
        self._pending_reads: list[str] = []  # buffered Read results for batching
        self._read_marker: int | None = None  # line index for in-place Read counter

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

    def _bullet_block(self, text: str) -> Table:
        """Render text with a ● bullet and proper hanging indent for wrapped lines."""
        t = Table(
            show_header=False, show_edge=False, show_lines=False,
            box=None, padding=0, expand=True,
        )
        t.add_column(width=2, no_wrap=True)
        t.add_column(ratio=1)
        t.add_row(Text.from_markup(f"[bold]{ASSISTANT_DOT}[/bold]"), Markdown(text))
        return t

    def update_stream(self, text: str) -> None:
        """Replace everything after the stream marker with new content."""
        if self._stream_marker is not None:
            del self.lines[self._stream_marker :]
            self._line_cache.clear()
            self.virtual_size = Size(self.virtual_size.width, len(self.lines))
        self.write(self._bullet_block(text.strip()))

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
        self.write(self._bullet_block(text))

    def tool_summary(
        self,
        tool_name: str,
        tool_input: dict[str, Any] | None,
        result_content: str,
        is_error: bool = False,
        tool: Any | None = None,
    ) -> None:
        """Render a tool summary using the tool's format_summary method."""
        from grimoire.core.tool import ToolSummary

        status_color = "rgb(255,107,128)" if is_error else "rgb(78,186,101)"

        if tool:
            summary = tool.format_summary(tool_input or {}, result_content, is_error)
        else:
            summary = ToolSummary(name=tool_name)

        # Header line: ● **Name**(context) detail
        header = f"  [{status_color}]{ASSISTANT_DOT}[/] [bold]{summary.name}[/bold]"
        if summary.context:
            header += f"({summary.context})"
        if summary.detail:
            header += f" [dim]{summary.detail}[/dim]"
        self.write(Text.from_markup(header))

        # Preview lines
        for line in summary.preview_lines:
            display = line[:120] + "..." if len(line) > 120 else line
            self.write(Text.from_markup(f"  [dim]{RESPONSE_GUTTER}  {display}[/dim]"))

        # Error detail (when the tool didn't produce its own preview)
        if is_error and not summary.preview_lines and result_content.strip():
            for line in result_content.strip().split("\n")[:5]:
                display = line[:120] + "..." if len(line) > 120 else line
                self.write(Text.from_markup(f"  [dim]{RESPONSE_GUTTER}  {display}[/dim]"))

    def add_tool_result(
        self,
        tool_name: str,
        tool_input: dict[str, Any] | None,
        result_content: str,
        is_error: bool = False,
        metadata: dict[str, Any] | None = None,
        tool: Any | None = None,
    ) -> None:
        """Render a tool result, batching consecutive Reads with a live counter."""
        if tool_name == "Read" and not is_error:
            inp = tool_input or {}
            path = inp.get("file_path", "file")
            short = path.rsplit("/", 1)[-1] if "/" in path else path
            lines = result_content.strip().split("\n") if result_content else []
            self._pending_reads.append(f"{short} ({len(lines)} lines)")
            self._update_read_counter()
        elif tool_name == "Agent" and metadata:
            self.flush_reads()
            self._render_agent_result(metadata, result_content, is_error)
        else:
            self.flush_reads()
            self.tool_summary(tool_name, tool_input, result_content, is_error, tool=tool)

    def _update_read_counter(self) -> None:
        """Update the Read counter line in-place."""
        n = len(self._pending_reads)
        if n == 1:
            label = f"  [rgb(78,186,101)]●[/] [bold]Read[/bold]({self._pending_reads[0]})"
        else:
            label = f"  [rgb(78,186,101)]●[/] [bold]Read[/bold] [dim]{n} files[/dim]"

        if self._read_marker is not None:
            # Replace the existing line
            del self.lines[self._read_marker :]
            self._line_cache.clear()
            self.virtual_size = Size(self.virtual_size.width, len(self.lines))
        else:
            # First Read — mark the position
            self._read_marker = len(self.lines)

        self.write(Text.from_markup(label))

    def flush_reads(self) -> None:
        """Finalize the Read counter — the line is already rendered, just clear state."""
        if self._pending_reads:
            self._pending_reads = []
        self._read_marker = None

    # ── Agent result rendering ───────────────────────────────────────────

    def _render_agent_result(
        self,
        metadata: dict[str, Any],
        result_content: str,
        is_error: bool,
    ) -> None:
        """Render a sub-agent result — inline for single, tree for batched."""
        agent_type = metadata.get("agent_type", "")

        if agent_type == "async_launch":
            # Background agent launched — simple inline
            desc = metadata.get("description", "agent")
            agent_id = metadata.get("agent_id", "")
            self.write(Text.from_markup(
                f"  [rgb(100,180,255)]{ASSISTANT_DOT}[/] [bold]Agent[/bold]({desc}) "
                f"[dim]launched in background · {agent_id}[/dim]"
            ))
            return

        if agent_type == "sync_complete":
            # Completed sync agent — inline compact format
            desc = metadata.get("description", metadata.get("agent_name", "agent"))
            tool_uses = metadata.get("tool_uses", 0)
            total_tokens = metadata.get("total_tokens", 0)
            duration = metadata.get("duration_seconds", 0)

            from grimoire.agents.runner import fmt_tokens
            tokens_str = fmt_tokens(total_tokens)
            status_color = "rgb(255,107,128)" if is_error else "rgb(78,186,101)"

            self.write(Text.from_markup(
                f"  [{status_color}]{ASSISTANT_DOT}[/] [bold]Agent[/bold]({desc}) "
                f"[dim]{tool_uses} tool uses · {tokens_str} tokens · {duration:.1f}s[/dim]"
            ))

            # Show first line of result as preview
            text = metadata.get("text", result_content)
            if text:
                first_line = text.strip().split("\n")[0][:120]
                self.write(Text.from_markup(
                    f"  [dim]{RESPONSE_GUTTER}  {first_line}[/dim]"
                ))
            return

        # Fallback for unknown agent types
        self.tool_summary("Agent", None, result_content, is_error)

    def render_agent_tree(self, results: list[dict[str, Any]]) -> None:
        """Render a tree of multiple agent results (for batched concurrent agents).

        Each item in results should be metadata dict from an AgentResult.
        """
        done = sum(1 for r in results if r.get("status") == "done")
        failed = sum(1 for r in results if r.get("status") == "failed")
        running = len(results) - done - failed

        # Header
        parts = []
        if running:
            parts.append(f"{running} agent{'s' if running != 1 else ''} running")
        if done:
            parts.append(f"{done} finished")
        if failed:
            parts.append(f"{failed} failed")
        header = ", ".join(parts)

        self.write(Text.from_markup(f"  {ASSISTANT_DOT} {header}"))

        from grimoire.agents.runner import fmt_tokens

        for i, r in enumerate(results):
            is_last = i == len(results) - 1
            branch = "└─" if is_last else "├─"
            gutter = "   " if is_last else "│  "

            desc = r.get("description", r.get("agent_name", "agent"))
            tool_uses = r.get("tool_uses", 0)
            total_tokens = r.get("total_tokens", 0)
            duration = r.get("duration_seconds", 0)
            status = r.get("status", "done")

            tokens_str = fmt_tokens(total_tokens)

            # Agent row
            self.write(Text.from_markup(
                f"   {branch} {desc} · {tool_uses} tool uses · "
                f"{tokens_str} tokens · {duration:.1f}s"
            ))

            # Status row
            if status == "done":
                self.write(Text.from_markup(
                    f"   {gutter}{RESPONSE_GUTTER}  [dim]Done[/dim]"
                ))
            elif status == "failed":
                error = r.get("error", "Unknown error")
                self.write(Text.from_markup(
                    f"   {gutter}{RESPONSE_GUTTER}  [rgb(255,107,128)]Failed: {error}[/]"
                ))
            elif status == "running":
                self.write(Text.from_markup(
                    f"   {gutter}{RESPONSE_GUTTER}  [dim]Running...[/dim]"
                ))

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
        max-height: 5;
        margin: 0 2 2 2;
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
        border-bottom: none;
        border-left: none;
        border-right: none;
    }

    PermissionPrompt > .option-list--option-highlighted {
        color: $foreground;
        background: rgb(50,50,65);
        text-style: none;
    }

    PermissionPrompt:focus > .option-list--option-highlighted {
        color: $foreground;
        background: rgb(50,50,65);
        text-style: none;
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
            self.add_option(Option(self._format_choice(i, label, selected=i == 0), id=opt_id))
        self.highlighted = 0

    def _format_choice(self, index: int, label: str, selected: bool) -> Text:
        """Format a choice label, highlighting the selected row."""
        num = index + 1
        if selected:
            return Text.from_markup(f"  [rgb(180,130,255)]{PROMPT_SYMBOL} {num}.[/] {label}")
        return Text.from_markup(f"    [dim]{num}.[/] [dim]{label}[/]")

    def _refresh_labels(self) -> None:
        """Update option labels so only the highlighted row shows ❯ and color."""
        idx = self.highlighted
        for i, (_opt_id, label) in enumerate(self._options_data):
            self.replace_option_prompt_at_index(i, self._format_choice(i, label, selected=i == idx))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        self._refresh_labels()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.post_message(self.PermissionChosen(event.option.id))

    def select_by_number(self, num: int) -> None:
        """Select an option by its 1-based number."""
        if 1 <= num <= len(self._options_data):
            opt_id = self._options_data[num - 1][0]
            self.post_message(self.PermissionChosen(opt_id))


# ── AskUser Prompt ────────────────────────────────────────────────────────────


class AskUserPrompt(Vertical):
    """Compound widget: option list with inline free-text for the AskUser tool."""

    DEFAULT_CSS = """
    AskUserPrompt {
        margin: 0 0 1 0;
        border: none;
        padding: 0;
        height: auto;
        max-height: 10;
        background: transparent;
        display: none;
    }

    AskUserPrompt > #askuser-options {
        height: auto;
        max-height: 8;
        border-top: solid rgb(136,136,136);
        border-bottom: none;
        border-left: none;
        border-right: none;
        padding: 0 1;
        scrollbar-size: 0 0;
        background: transparent;
    }

    AskUserPrompt > #askuser-options:focus {
        border-top: solid rgb(200,200,200);
    }

    AskUserPrompt > #askuser-options > .option-list--option-highlighted {
        color: $foreground;
        background: rgb(50,50,65);
        text-style: none;
    }

    AskUserPrompt > #askuser-options:focus > .option-list--option-highlighted {
        color: $foreground;
        background: rgb(50,50,65);
        text-style: none;
    }

    AskUserPrompt > #askuser-options > .option-list--option {
        padding: 0;
    }
    """

    class AnswerChosen(TextualMessage):
        def __init__(self, answer: str) -> None:
            super().__init__()
            self.answer = answer

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._options_data: list[dict[str, str]] = []
        self._in_freetext = False
        self._freetext_buffer = ""
        self._allow_other = True

    def compose(self) -> ComposeResult:
        yield OptionList(id="askuser-options")

    def set_question(
        self, question: str, options: list[dict[str, str]], *, allow_other: bool = True
    ) -> None:
        """Populate options. Appends 'Other' for free-text unless allow_other=False."""
        self._options_data = list(options)
        self._in_freetext = False
        self._freetext_buffer = ""
        self._allow_other = allow_other
        opts = self.query_one("#askuser-options", OptionList)
        opts.clear_options()

        all_choices = list(options)
        if allow_other:
            all_choices.append({"label": "Other", "description": "Type a custom answer"})
        other_idx = len(options) if allow_other else -1
        for i, opt in enumerate(all_choices):
            opts.add_option(
                Option(
                    self._format_choice(i, opt["label"], selected=i == 0, is_other=i == other_idx),
                    id=f"askuser-opt-{i}",
                )
            )
        opts.highlighted = 0

    def activate(self) -> None:
        """Focus the option list. Call this when showing the prompt interactively."""
        self.query_one("#askuser-options", OptionList).focus()

    def _format_choice(
        self, index: int, label: str, selected: bool, is_other: bool = False
    ) -> Text:
        num = index + 1
        if is_other and self._in_freetext:
            # Show typed text inline with cursor
            return Text.from_markup(
                f"  [rgb(180,130,255)]{PROMPT_SYMBOL} {num}.[/] {self._freetext_buffer}▏"
            )
        if is_other:
            if selected:
                return Text.from_markup(
                    f"  [rgb(180,130,255)]{PROMPT_SYMBOL} {num}.[/] [dim][reverse]{label[0]}[/reverse]{label[1:]}[/]"
                )
            return Text.from_markup(f"    [dim]{num}. {label}[/]")
        if selected:
            return Text.from_markup(f"  [rgb(180,130,255)]{PROMPT_SYMBOL} {num}.[/] {label}")
        return Text.from_markup(f"    [dim]{num}.[/] [dim]{label}[/]")

    def _refresh_labels(self) -> None:
        opts = self.query_one("#askuser-options", OptionList)
        idx = opts.highlighted
        all_choices = list(self._options_data)
        if self._allow_other:
            all_choices.append({"label": "Other", "description": "Type a custom answer"})
        for i, opt in enumerate(all_choices):
            is_other = self._allow_other and i == len(self._options_data)
            opts.replace_option_prompt_at_index(
                i, self._format_choice(i, opt["label"], selected=i == idx, is_other=is_other)
            )

    def _refresh_other_label(self) -> None:
        """Update just the 'Other' row to show the current freetext buffer."""
        opts = self.query_one("#askuser-options", OptionList)
        other_idx = len(self._options_data)
        opts.replace_option_prompt_at_index(
            other_idx,
            self._format_choice(other_idx, "Other", selected=True, is_other=True),
        )

    def _enter_freetext(self) -> None:
        """Switch to inline free-text mode on the Other row."""
        self._in_freetext = True
        self._freetext_buffer = ""
        opts = self.query_one("#askuser-options", OptionList)
        opts.highlighted = len(self._options_data)  # highlight the Other row
        self._refresh_other_label()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_list.id == "askuser-options" and not self._in_freetext:
            self._refresh_labels()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id != "askuser-options":
            return
        selected_idx = event.option_index

        if self._allow_other and selected_idx == len(self._options_data):
            self._enter_freetext()
        else:
            label = self._options_data[selected_idx]["label"]
            self.post_message(self.AnswerChosen(label))

    def process_freetext_key(self, key: str, character: str | None) -> bool:
        """Handle a keystroke during freetext mode. Returns True if consumed."""
        if key == "enter":
            if self._freetext_buffer.strip():
                self.post_message(self.AnswerChosen(self._freetext_buffer.strip()))
            return True
        elif key == "escape":
            self._in_freetext = False
            self._freetext_buffer = ""
            self._refresh_labels()
            return True
        elif key == "backspace":
            if self._freetext_buffer:
                self._freetext_buffer = self._freetext_buffer[:-1]
                self._refresh_other_label()
            return True
        elif character and len(character) == 1 and character.isprintable():
            self._freetext_buffer += character
            self._refresh_other_label()
            return True
        return True  # consume all keys in freetext mode

    def select_by_number(self, num: int) -> None:
        """Select an option by its 1-based number."""
        if self._in_freetext:
            return
        total = len(self._options_data) + (1 if self._allow_other else 0)
        if 1 <= num <= total:
            if self._allow_other and num == total:
                self._enter_freetext()
            else:
                label = self._options_data[num - 1]["label"]
                self.post_message(self.AnswerChosen(label))

    def handle_escape(self) -> None:
        """Escape: if in free-text mode, go back to options. Otherwise cancel."""
        if self._in_freetext:
            self._in_freetext = False
            self._freetext_buffer = ""
            self._refresh_labels()
        else:
            self.post_message(self.AnswerChosen("User declined to answer"))


# ── Tool Parameter Form ───────────────────────────────────────────────────��───


class ToolParamForm(Vertical):
    """Inline form for entering tool parameters before manual execution."""

    DEFAULT_CSS = """
    ToolParamForm {
        margin: 0 0 1 0;
        border: none;
        padding: 0;
        height: auto;
        max-height: 20;
        background: transparent;
        display: none;
    }

    ToolParamForm > .form-title {
        padding: 0 1;
        color: rgb(180,130,255);
        text-style: bold;
    }

    ToolParamForm > .form-hint {
        padding: 0 1;
        color: rgb(136,136,136);
    }

    ToolParamForm > .param-label {
        padding: 0 1;
        margin-top: 1;
    }

    ToolParamForm > .param-input {
        border: none;
        padding: 0 1;
        height: 1;
        margin: 0;
    }

    ToolParamForm > .param-input:focus {
        border: none;
        background-tint: rgb(50,50,65) 30%;
    }
    """

    class FormSubmitted(TextualMessage):
        def __init__(self, values: dict[str, str]) -> None:
            super().__init__()
            self.values = values

    class FormCancelled(TextualMessage):
        pass

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._param_names: list[str] = []
        self._param_schema: dict[str, Any] = {}
        self._required: set[str] = set()

    def compose(self) -> ComposeResult:
        yield Static("", classes="form-title")
        yield Static("", classes="form-hint")

    async def set_tool(self, tool: Any) -> None:
        """Populate the form with fields for the tool's parameters."""
        # Remove old param widgets — await to ensure they're gone before mounting new ones
        old = list(self.query(".param-label, .param-input"))
        for widget in old:
            await widget.remove()

        schema = tool.input_schema.model_json_schema()
        props = schema.get("properties", {})
        self._required = set(schema.get("required", []))
        self._param_names = list(props.keys())
        self._param_schema = props

        title = self.query_one(".form-title", Static)
        title.update(f" Run: {tool.name}")

        hint = self.query_one(".form-hint", Static)

        if not props:
            hint.update(" No parameters needed. Press Enter to run, Esc to cancel.")
            return

        hint.update(" Tab: next field | Enter: submit | Esc: cancel")

        # Mount label+input pairs after the hint
        for i, (param_name, param_info) in enumerate(props.items()):
            ptype = param_info.get("type", "any")
            default = param_info.get("default")
            req = "*" if param_name in self._required else ""
            default_str = f", default: {default}" if default is not None else ""
            label_text = f" {param_name}{req} ({ptype}{default_str})"

            desc = param_info.get("description", "")
            placeholder = desc[:60] if desc else ""

            label_w = Static(label_text, classes="param-label")
            input_w = Input(placeholder=placeholder, classes="param-input")
            await self.mount(label_w)
            await self.mount(input_w)

    def activate(self) -> None:
        """Focus the first input field."""
        inputs = list(self.query(".param-input"))
        if inputs:
            inputs[0].focus()

    def collect_values(self) -> dict[str, str]:
        """Collect raw string values from all input fields."""
        values: dict[str, str] = {}
        inputs = list(self.query(".param-input"))
        for i, param_name in enumerate(self._param_names):
            if i < len(inputs):
                values[param_name] = inputs[i].value
        return values

    def on_key(self, event: Any) -> None:
        """Handle Enter to submit and Escape to cancel."""
        if event.key == "enter":
            event.prevent_default()
            event.stop()
            self.post_message(self.FormSubmitted(self.collect_values()))
        elif event.key == "escape":
            event.prevent_default()
            event.stop()
            self.post_message(self.FormCancelled())


# ── Prompt Input ──────────────────────────────────────────────────────────────


class PromptInput(Input):
    DEFAULT_CSS = """
    PromptInput {
        margin: 0;
        border: none;
        padding: 0 1;
        height: 1;
    }

    PromptInput:focus {
        border: none;
        background-tint: transparent;
    }
    """

    def watch_has_focus(self, focused: bool) -> None:
        """Update gradient border widgets when focus changes."""
        try:
            self.app.query_one("#border-top", GradientBorderTop).update_focused(focused)
            self.app.query_one("#border-bottom", GradientBorderBottom).update_focused(focused)
        except Exception:
            pass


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
        lsp_manager: Any | None = None,
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self.provider = provider
        self.tools = tools
        self.system_prompt = system_prompt
        self.cwd = cwd
        self.lsp_manager = lsp_manager
        self.messages: list[Message] = []
        self._streaming = False
        self._last_ctrl_c: float = 0.0

        # Agent registry for sub-agent system
        from grimoire.agents import create_agent_registry

        self.agent_registry = create_agent_registry(cwd=cwd)

        # Skill registry for inline prompt injection
        from grimoire.skills import create_skill_registry

        self.skill_registry = create_skill_registry(cwd=cwd)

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
        from grimoire import __version__

        yield Static(f" [rgb(180,130,255)]{PRODUCT_NAME}[/] [dim]v{__version__}[/]", id="title-bar")
        yield ChatDisplay(id="chat", highlight=True, markup=True, wrap=True)
        yield StreamingIndicator(id="indicator")
        yield CommandDropdown(id="cmd-dropdown")
        yield PermissionPrompt(id="perm-prompt")
        yield AskUserPrompt(id="askuser-prompt")
        yield ToolParamForm(id="tool-param-form")
        yield GradientBorderTop(id="border-top")
        yield PromptInput(
            placeholder=f" {PROMPT_SYMBOL} Type a message... (/ for commands)", id="input"
        )
        yield GradientBorderBottom(id="border-bottom")
        mode = self.permission_mode.value
        color = MODE_COLORS.get(mode, "rgb(136,136,136)")
        yield Static(
            f" [{color}]{mode}[/] [dim]shift+tab[/]",
            id="status-bar",
        )

    def on_mount(self) -> None:
        from grimoire.ui.mascot import render_cat_colored

        chat = self.query_one("#chat", ChatDisplay)
        cat_lines = render_cat_colored()

        from pathlib import Path

        from grimoire.constants.models import display_name

        display_cwd = self.cwd.replace(str(Path.home()), "~", 1)
        title_lines = [
            f"[rgb(227,152,80)]{display_name(self.provider.model)}[/]",
            f"[dim]{display_cwd}[/dim]",
            "",
        ]

        chat.write(Text(""))
        max_lines = max(len(cat_lines), len(title_lines))
        for i in range(max_lines):
            cat_part = cat_lines[i] if i < len(cat_lines) else "           "
            title_part = title_lines[i] if i < len(title_lines) else ""
            if title_part:
                chat.write(Text.from_markup(f"  {cat_part}     {title_part}"))
            else:
                chat.write(Text.from_markup(f"  {cat_part}"))
        chat.write(Text(""))

        self.query_one("#indicator", StreamingIndicator).hide()
        self.query_one("#input", PromptInput).focus()

        # Start usage gradient poller
        self._start_usage_poller()

        # Start LSP servers in background (non-blocking)
        if self.lsp_manager:
            self._start_lsp()

    def _start_usage_poller(self) -> None:
        """Start polling API usage to update the gradient border fill."""
        from grimoire.services.usage_poller import UsagePoller

        def on_ratio_change(ratio: float) -> None:
            try:
                self.query_one("#border-top", GradientBorderTop).update_fill_ratio(ratio)
                self.query_one("#border-bottom", GradientBorderBottom).update_fill_ratio(ratio)
            except Exception:
                pass

        self._usage_poller = UsagePoller(on_change=on_ratio_change)
        self._usage_poller.start()

    @work(thread=False)
    async def _start_lsp(self) -> None:
        """Start LSP servers in background. Failures are non-fatal."""
        try:
            await self.lsp_manager.start()
        except Exception:
            pass

    def on_unmount(self) -> None:
        if hasattr(self, "_usage_poller"):
            self._usage_poller.stop()

    async def _shutdown(self) -> None:
        """Gracefully stop LSP servers before Textual tears down the event loop."""
        if self.lsp_manager:
            try:
                await self.lsp_manager.stop()
            except Exception:
                pass
        await super()._shutdown()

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
        """Handle keys for dropdown navigation, permission prompts, ask-user, and tool form."""
        # Tool param form — let the form widget handle all keys
        if getattr(self, "_waiting_toolform", False):
            return

        # AskUser prompt — handle number keys and escape
        if getattr(self, "_waiting_askuser", False):
            askuser = self.query_one("#askuser-prompt", AskUserPrompt)
            if askuser._in_freetext:
                # Route all keys to the inline freetext handler
                event.prevent_default()
                event.stop()
                askuser.process_freetext_key(event.key, event.character)
            else:
                # Auto-enter freetext if hovering "Other" and typing a printable char
                opts = askuser.query_one("#askuser-options", OptionList)
                on_other = opts.highlighted == len(askuser._options_data)
                if on_other and event.character and event.character.isprintable():
                    event.prevent_default()
                    event.stop()
                    askuser._enter_freetext()
                    askuser.process_freetext_key(event.key, event.character)
                elif event.key in ("1", "2", "3", "4", "5", "6", "7", "8", "9"):
                    event.prevent_default()
                    event.stop()
                    askuser.select_by_number(int(event.key))
                elif event.key == "escape":
                    event.prevent_default()
                    event.stop()
                    askuser.handle_escape()
            return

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
            elif dropdown.option_count > 0:
                dropdown.highlighted = dropdown.option_count - 1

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

    # ── AskUser selection ────────────────────────────────────────────────

    @on(AskUserPrompt.AnswerChosen)
    def on_askuser_answer(self, event: AskUserPrompt.AnswerChosen) -> None:
        """Handle ask-user prompt answer."""
        if getattr(self, "_waiting_askuser", False):
            self._askuser_response = event.answer
            self._askuser_event.set()

    # ── Tool param form selection ───────────────────────────────────────

    @on(ToolParamForm.FormSubmitted)
    def on_form_submitted(self, event: ToolParamForm.FormSubmitted) -> None:
        if getattr(self, "_waiting_toolform", False):
            self._toolform_response = event.values
            self._toolform_event.set()

    @on(ToolParamForm.FormCancelled)
    def on_form_cancelled(self, event: ToolParamForm.FormCancelled) -> None:
        if getattr(self, "_waiting_toolform", False):
            self._toolform_response = None
            self._toolform_event.set()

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
        """Cycle through permission modes: default → accept_edits → plan → pair → default."""
        from grimoire.core.permission import PermissionMode

        cycle = [
            PermissionMode.DEFAULT,
            PermissionMode.ACCEPT_EDITS,
            PermissionMode.PLAN,
            PermissionMode.PAIR,
        ]

        # If current mode is not in the cycle (e.g. AUTO), start from default
        if self.permission_mode in cycle:
            current_idx = cycle.index(self.permission_mode)
        else:
            current_idx = -1
        new_mode = cycle[(current_idx + 1) % len(cycle)]

        old_mode = self.permission_mode

        # Stash pre-mode for restoring later
        if new_mode == PermissionMode.PLAN:
            self._pre_plan_mode = self.permission_mode
        elif new_mode == PermissionMode.PAIR:
            self._pre_pair_mode = self.permission_mode

        self.permission_mode = new_mode
        self._update_status_bar()

        # Inject mode transition message so the model knows
        if old_mode in (PermissionMode.PAIR, PermissionMode.PLAN):
            self._inject_mode_change_message(
                f"Exited {old_mode.value} mode. Now in {new_mode.value} mode. "
                f"You can now make edits, run tools, and take actions."
            )

    def _update_status_bar(self) -> None:
        """Refresh the status bar with current model and mode."""
        mode = self.permission_mode.value
        color = MODE_COLORS.get(mode, "rgb(136,136,136)")
        status_bar = self.query_one("#status-bar", Static)
        status_bar.update(f" [{color}]{mode}[/] [dim]shift+tab[/]")
        status_bar.refresh()

    def _inject_mode_change_message(self, message: str) -> None:
        """Inject a system context message into the conversation history.

        This ensures the model knows the mode changed, even when it sees
        old pair/plan mode behavior in earlier messages.
        """
        from grimoire.core.message import create_user_message

        self.messages.append(create_user_message(f"[System: {message}]"))

    # ── Permission callback ───────────────────────────────────────────────

    async def _permission_callback(
        self, tool: Any, tool_input: Any, warning: str | None = None
    ) -> Any:
        """Prompt the user — swap input box for permission selector."""
        import asyncio as _aio

        from grimoire.core.tool import PermissionResult

        chat = self.query_one("#chat", ChatDisplay)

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

        # Show destructive command warning if present
        if warning:
            chat.write(chat._text(f"  [rgb(255,180,50)]{warning}[/]", markup=True))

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

    # ── Session picker ────────────────────────────────────────────────────

    async def show_session_picker(self, sessions: list) -> str | None:
        """Show an interactive session picker. Returns session_id or None."""
        import asyncio as _aio

        from grimoire.utils.session import format_relative_time

        chat = self.query_one("#chat", ChatDisplay)
        input_widget = self.query_one("#input", PromptInput)
        askuser_prompt = self.query_one("#askuser-prompt", AskUserPrompt)

        # Build options — each label has sid_short, age, msg count, preview
        options: list[dict[str, str]] = []
        sid_map: dict[str, str] = {}  # label -> session_id
        for s in sessions:
            sid_short = s.session_id[:8]
            age_str = format_relative_time(s.modified)
            preview = s.first_message[:40]
            if len(s.first_message) > 40:
                preview += "…"
            label = f"{sid_short}  {age_str:>10s}  {s.message_count:>3d} msgs  {preview}"
            options.append({"label": label, "description": ""})
            sid_map[label] = s.session_id

        chat.write(Text(""))
        chat.write(Text.from_markup("  [bold]Select a session to resume:[/bold]"))

        input_widget.display = False
        askuser_prompt.set_question("Select a session to resume:", options)
        askuser_prompt.display = True
        askuser_prompt.activate()

        self._askuser_response: str | None = None
        self._askuser_event = _aio.Event()
        self._waiting_askuser = True

        await self._askuser_event.wait()
        self._waiting_askuser = False

        askuser_prompt.display = False
        input_widget.display = True
        input_widget.focus()

        answer = self._askuser_response
        if not answer or answer == "User declined to answer":
            return None

        # Direct match from the option labels
        if answer in sid_map:
            return sid_map[answer]

        # "Other" free-text: treat as session ID prefix
        for s in sessions:
            if s.session_id.startswith(answer.strip()):
                return s.session_id

        return None

    async def show_model_picker(self) -> str | None:
        """Show an interactive model picker. Returns model alias or None."""
        import asyncio as _aio

        from grimoire.constants.models import display_name, known_models

        chat = self.query_one("#chat", ChatDisplay)
        input_widget = self.query_one("#input", PromptInput)
        askuser_prompt = self.query_one("#askuser-prompt", AskUserPrompt)

        current_model = self.provider.model
        models = known_models()

        options: list[dict[str, str]] = []
        alias_map: dict[str, str] = {}  # label -> first alias
        for m in models:
            marker = " (current)" if m.api_id == current_model else ""
            label = f"{m.display_name}{marker}"
            alias = m.aliases[0] if m.aliases else m.api_id
            options.append({"label": label, "description": alias})
            alias_map[label] = alias

        chat.write(Text(""))
        current_display = display_name(current_model)
        chat.write(Text.from_markup(
            f"  [bold]Select a model[/bold] [dim](current: {current_display})[/dim]"
        ))

        input_widget.display = False
        askuser_prompt.set_question("Select a model:", options)
        askuser_prompt.display = True
        askuser_prompt.activate()

        self._askuser_response: str | None = None
        self._askuser_event = _aio.Event()
        self._waiting_askuser = True

        try:
            await self._askuser_event.wait()
        finally:
            self._waiting_askuser = False
            askuser_prompt.display = False
            input_widget.display = True
            input_widget.focus()

        answer = self._askuser_response
        if not answer or answer == "User declined to answer":
            return None

        # Match from option labels
        if answer in alias_map:
            return alias_map[answer]

        # Free-text: pass through as model name/alias
        return answer.strip() or None

    async def show_tool_picker(self, tools: list) -> str | None:
        """Show an interactive tool picker. Returns tool name or None."""
        import asyncio as _aio

        chat = self.query_one("#chat", ChatDisplay)
        input_widget = self.query_one("#input", PromptInput)
        askuser_prompt = self.query_one("#askuser-prompt", AskUserPrompt)

        options: list[dict[str, str]] = []
        name_map: dict[str, str] = {}  # label -> tool.name
        for t in tools:
            rw = "read-only" if t.is_read_only else "read-write"
            label = f"{t.name:<16s} \\[{rw}]  {t.description[:50]}"
            if len(t.description) > 50:
                label += "…"
            options.append({"label": label, "description": ""})
            name_map[label] = t.name

        chat.write(Text(""))
        chat.write(Text.from_markup("  [bold]Select a tool to view details:[/bold]"))

        input_widget.display = False
        askuser_prompt.set_question("Select a tool to view details:", options, allow_other=False)
        askuser_prompt.display = True
        askuser_prompt.activate()

        self._askuser_response: str | None = None
        self._askuser_event = _aio.Event()
        self._waiting_askuser = True

        await self._askuser_event.wait()
        self._waiting_askuser = False

        askuser_prompt.display = False
        input_widget.display = True
        input_widget.focus()

        answer = self._askuser_response
        if not answer or answer == "User declined to answer":
            return None

        if answer in name_map:
            return name_map[answer]

        # Free-text: match by tool name
        for t in tools:
            if t.name.lower() == answer.strip().lower():
                return t.name

        return None

    async def show_tool_action_picker(
        self, tool_name: str, *, actions: list[str] | None = None
    ) -> str | None:
        """Show action picker for a tool. Returns 'details', 'run', or None.

        actions defaults to ['details', 'run']. Pass ['run'] to only offer Run.
        """
        import asyncio as _aio

        if actions is None:
            actions = ["details", "run"]

        chat = self.query_one("#chat", ChatDisplay)
        input_widget = self.query_one("#input", PromptInput)
        askuser_prompt = self.query_one("#askuser-prompt", AskUserPrompt)

        action_labels = {
            "details": f"View details for {tool_name}",
            "run": f"Run {tool_name}",
        }
        options = [{"label": action_labels[a], "description": ""} for a in actions]
        label_map = {action_labels[a]: a for a in actions}

        chat.write(Text(""))
        chat.write(Text.from_markup(f"  [bold]{tool_name}[/bold]"))

        input_widget.display = False
        askuser_prompt.set_question(
            f"What would you like to do with {tool_name}?",
            options,
            allow_other=False,
        )
        askuser_prompt.display = True
        askuser_prompt.activate()

        self._askuser_response: str | None = None
        self._askuser_event = _aio.Event()
        self._waiting_askuser = True

        await self._askuser_event.wait()
        self._waiting_askuser = False

        askuser_prompt.display = False
        input_widget.display = True
        input_widget.focus()

        answer = self._askuser_response
        if not answer or answer == "User declined to answer":
            return None
        return label_map.get(answer)

    async def show_tool_param_form(self, tool: Any) -> dict[str, str] | None:
        """Show the parameter form for a tool. Returns raw string values or None."""
        import asyncio as _aio

        input_widget = self.query_one("#input", PromptInput)
        form = self.query_one("#tool-param-form", ToolParamForm)

        input_widget.display = False
        await form.set_tool(tool)
        form.display = True
        form.activate()

        self._toolform_response: dict[str, str] | None = None
        self._toolform_event = _aio.Event()
        self._waiting_toolform = True

        await self._toolform_event.wait()
        self._waiting_toolform = False

        form.display = False
        input_widget.display = True
        input_widget.focus()

        return self._toolform_response

    async def run_tool_manually(self, tool: Any, chat: ChatDisplay) -> None:
        """Run a tool manually with user-provided parameters."""
        import json
        from uuid import uuid4

        from grimoire.core.message import (
            AssistantMessage,
            TextBlock,
            ToolUseBlock,
            create_tool_result_message,
        )
        from grimoire.core.tool import ToolUseContext

        # Check if tool has parameters
        schema = tool.input_schema.model_json_schema()
        props = schema.get("properties", {})
        required = set(schema.get("required", []))

        if props:
            raw_values = await self.show_tool_param_form(tool)
            if raw_values is None:
                chat.info("Cancelled.")
                return
        else:
            raw_values = {}

        # Parse string values to typed values
        parsed: dict[str, Any] = {}
        for param_name, raw_val in raw_values.items():
            if not raw_val and param_name not in required:
                continue  # skip optional empty fields
            if not raw_val and param_name in required:
                chat.error(f"  Required parameter '{param_name}' cannot be empty.")
                return

            param_info = props.get(param_name, {})
            ptype = param_info.get("type", "string")
            try:
                if ptype == "integer":
                    parsed[param_name] = int(raw_val)
                elif ptype == "number":
                    parsed[param_name] = float(raw_val)
                elif ptype == "boolean":
                    parsed[param_name] = raw_val.lower() in ("true", "1", "yes")
                elif ptype in ("array", "object"):
                    parsed[param_name] = json.loads(raw_val)
                else:
                    parsed[param_name] = raw_val
            except (ValueError, json.JSONDecodeError) as e:
                chat.error(f"  Invalid value for '{param_name}' ({ptype}): {e}")
                return

        # Validate with Pydantic
        try:
            validated_input = tool.input_schema(**parsed)
        except Exception as e:
            chat.error(f"  Validation error: {e}")
            return

        # Build context
        context = ToolUseContext(
            cwd=self.cwd,
            permission_mode=self.permission_mode,
            permission_callback=self._permission_callback,
            session_id=self.session_id,
            lsp_manager=self.lsp_manager,
        )

        # Check permissions
        perm = await tool.check_permissions(validated_input, context)
        if not perm.allowed:
            chat.error(f"  Permission denied: {perm.reason}")
            return

        # Execute
        try:
            result = await tool.call(validated_input, context)
        except Exception as e:
            chat.error(f"  Tool error: {e}")
            return

        # Render full result in chat (capped for sanity)
        chat.flush_reads()
        status_color = "rgb(255,107,128)" if result.is_error else "rgb(78,186,101)"
        chat.write(Text.from_markup(
            f"  [{status_color}]{ASSISTANT_DOT}[/] [bold]{tool.name}[/bold] result:"
        ))
        max_lines = 200
        output = result.content.strip() if result.content else ""
        lines = output.split("\n")
        for line in lines[:max_lines]:
            display = line[:200] + "…" if len(line) > 200 else line
            chat.write(Text.from_markup(f"  [dim]{RESPONSE_GUTTER}  {display}[/dim]"))
        if len(lines) > max_lines:
            chat.write(Text.from_markup(
                f"  [dim]{RESPONSE_GUTTER}  … +{len(lines) - max_lines} lines truncated[/dim]"
            ))

        # Inject into conversation so the AI sees it
        tool_use_id = f"manual_{uuid4().hex[:12]}"

        assistant_msg = AssistantMessage(
            content=[
                TextBlock(text=f"[User manually ran {tool.name}]"),
                ToolUseBlock(id=tool_use_id, name=tool.name, input=parsed),
            ],
            stop_reason="tool_use",
        )
        result_msg = create_tool_result_message(
            tool_use_id, result.content, result.is_error
        )

        self.messages.append(assistant_msg)
        self.messages.append(result_msg)

    # ── Query loop ────────────────────────────────────────────────────────

    @work(exclusive=True)
    async def _run_query(self) -> None:
        chat = self.query_one("#chat", ChatDisplay)
        indicator = self.query_one("#indicator", StreamingIndicator)

        self._streaming = True
        indicator.show_streaming()

        streaming_started = False

        permission_callback = self._permission_callback

        async def ask_user_callback(question: str, options: list[dict]) -> str:
            """Show the AskUser prompt and wait for the user's answer."""
            import asyncio as _aio

            chat.write(Text(""))
            chat.write(Text.from_markup(f"  [bold]{question}[/bold]"))

            input_widget = self.query_one("#input", PromptInput)
            askuser_prompt = self.query_one("#askuser-prompt", AskUserPrompt)

            input_widget.display = False
            askuser_prompt.set_question(question, options)
            askuser_prompt.display = True
            askuser_prompt.activate()

            self._askuser_response: str | None = None
            self._askuser_event = _aio.Event()
            self._waiting_askuser = True

            await self._askuser_event.wait()
            self._waiting_askuser = False

            askuser_prompt.display = False
            input_widget.display = True
            input_widget.focus()

            answer = self._askuser_response or "No answer provided"
            chat.info(f"  → {answer}")
            return answer

        async def mode_change_callback(action: str) -> str:
            """Handle mode transitions requested by tools (ExitPairMode, ExitPlanMode)."""
            import asyncio as _aio

            from grimoire.core.permission import PermissionMode
            from grimoire.utils.plans import get_plan, get_plan_file_path

            if action == "exit_pair":
                # Pair → Plan transition
                self.permission_mode = PermissionMode.PLAN
                self._pre_plan_mode = getattr(self, "_pre_pair_mode", PermissionMode.DEFAULT)
                self._update_status_bar()
                context.permission_mode = self.permission_mode

                plan_path = get_plan_file_path(self.session_id)
                chat.write(Text(""))
                chat.write(
                    Text.from_markup(
                        "[rgb(100,180,255)]Transitioned to plan mode.[/] "
                        "Use your investigation findings to build a plan."
                    )
                )
                chat.info(f"  Plan file: {plan_path}")
                return (
                    "Exited pair mode. You are now in plan mode. "
                    "Use your investigation findings to produce a concrete implementation plan. "
                    f"Write your plan to {plan_path}. "
                    "When done, call ExitPlanMode to present it for approval."
                )

            elif action == "exit_plan":
                # Plan → approval flow → execution mode
                plan = get_plan(self.session_id)
                plan_path = get_plan_file_path(self.session_id)

                if not plan:
                    return "No plan to approve — write a plan file first."

                # Display the plan
                chat.write(Text(""))
                chat.write(
                    Text.from_markup(f"[bold]Plan[/bold] [dim]({plan_path})[/dim]")
                )
                chat.write(Text(""))
                chat.write(Markdown(plan))
                chat.write(Text(""))

                # Show approval prompt with execution mode choices
                input_widget = self.query_one("#input", PromptInput)
                perm_prompt = self.query_one("#perm-prompt", PermissionPrompt)

                input_widget.display = False
                perm_prompt.set_choices(
                    [
                        ("approve_default", "Approve — execute in default mode"),
                        ("approve_accept", "Approve — execute in accept edits mode"),
                        ("reject", "Reject — give feedback"),
                        ("continue", "Continue editing plan"),
                    ]
                )
                perm_prompt.display = True
                perm_prompt.focus()

                self._permission_response = None
                self._permission_event = _aio.Event()
                self._waiting_permission = True

                await self._permission_event.wait()
                self._waiting_permission = False

                perm_prompt.display = False
                input_widget.display = True
                input_widget.focus()

                response = self._permission_response

                if response == "approve_default":
                    self.permission_mode = PermissionMode.DEFAULT
                    self._update_status_bar()
                    context.permission_mode = self.permission_mode
                    chat.write(
                        Text.from_markup("[rgb(78,186,101)]Plan approved.[/] Now in default mode.")
                    )
                    return (
                        "Plan approved by user. You are now in default mode. "
                        "You can now make edits, run tools, and take actions. "
                        "Execute the plan."
                    )
                elif response == "approve_accept":
                    self.permission_mode = PermissionMode.ACCEPT_EDITS
                    self._update_status_bar()
                    context.permission_mode = self.permission_mode
                    chat.write(
                        Text.from_markup(
                            "[rgb(78,186,101)]Plan approved.[/] Now in accept edits mode."
                        )
                    )
                    return (
                        "Plan approved by user. You are now in accept edits mode. "
                        "File edits are auto-approved. Execute the plan."
                    )
                elif response == "reject":
                    chat.write(
                        Text.from_markup(
                            "[rgb(255,107,128)]Plan rejected.[/] Still in plan mode."
                        )
                    )
                    return "Plan rejected by user. Still in plan mode. Revise the plan based on feedback."
                else:
                    chat.info("Continuing in plan mode.")
                    return "User chose to continue editing. Still in plan mode."

            return f"Unknown mode change action: {action}"

        context = ToolUseContext(
            cwd=self.cwd,
            permission_mode=self.permission_mode,
            permission_callback=permission_callback,
            ask_user_callback=ask_user_callback,
            session_id=self.session_id,
            mode_change_callback=mode_change_callback,
            lsp_manager=self.lsp_manager,
        )

        # Build system prompt — inject mode-specific instructions if active
        from grimoire.core.permission import PermissionMode

        system_prompt = list(self.system_prompt)
        if self.permission_mode == PermissionMode.PLAN:
            from grimoire.constants.prompts import get_plan_mode_instructions
            from grimoire.utils.plans import get_plan, get_plan_file_path

            plan_path = get_plan_file_path(self.session_id)
            plan_exists = get_plan(self.session_id) is not None
            system_prompt.append(get_plan_mode_instructions(plan_path, plan_exists))
        elif self.permission_mode == PermissionMode.PAIR:
            from grimoire.constants.prompts import get_pair_mode_instructions

            system_prompt.append(get_pair_mode_instructions())

        # Filter tools based on current mode — only show mode-exit tools when relevant
        from grimoire.core.tool import ToolRegistry

        active_tools = ToolRegistry()
        for tool in self.tools.all():
            if tool.name == "ExitPairMode" and self.permission_mode != PermissionMode.PAIR:
                continue
            if tool.name == "ExitPlanMode" and self.permission_mode != PermissionMode.PLAN:
                continue
            # Exclude Agent tool in read-only modes
            if tool.name == "Agent" and self.permission_mode in (
                PermissionMode.PLAN, PermissionMode.PAIR,
            ):
                continue
            active_tools.register(tool)

        # Configure the Agent tool with runtime dependencies
        agent_tool = active_tools.get("Agent")
        if agent_tool:
            from grimoire.tools.agent import AgentTool

            if isinstance(agent_tool, AgentTool):
                agent_tool.configure(
                    agent_registry=self.agent_registry,
                    parent_provider=self.provider,
                    parent_tools=active_tools,
                    parent_context=context,
                )

        # Configure the Skill tool with the skill registry
        skill_listing = self.skill_registry.available_descriptions()
        skill_tool = active_tools.get("Skill")
        if skill_tool:
            from grimoire.tools.skill import SkillTool

            if isinstance(skill_tool, SkillTool):
                skill_tool.configure(
                    skill_registry=self.skill_registry, skills_desc=skill_listing
                )

        # Add skill listing to system prompt if skills are available
        if skill_listing:
            system_prompt.append(
                f"<system-reminder>\nAvailable skills for the Skill tool:\n"
                f"{skill_listing}\n</system-reminder>"
            )

        params = QueryParams(
            messages=list(self.messages),
            system_prompt=system_prompt,
            tools=active_tools,
            provider=self.provider,
            context=context,
        )

        text_buffer: list[str] = []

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

        try:
            async for event in query(params):
                match event.type:
                    case "stream":
                        if event.stream_event and event.stream_event.type == "text_delta":
                            chat.flush_reads()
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
                            chat.add_tool_result(
                                tool_name,
                                event.tool_input,
                                event.tool_result.content,
                                event.tool_result.is_error,
                                metadata=event.tool_result.metadata,
                                tool=active_tools.get(tool_name),
                            )

                        indicator.show_streaming()

                    case "turn_complete":
                        _flush_text()
                        streaming_started = False
                        indicator.show_streaming()

                    case "done":
                        chat.flush_reads()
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
