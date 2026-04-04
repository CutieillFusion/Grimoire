"""The /tools command — browse and run available tools."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from grimoire.ui.app import ChatDisplay, GrimoireApp


def _format_tool_detail(tool) -> str:
    """Build a rich-markup detail view for a single tool."""
    lines: list[str] = []
    lines.append(f"  [bold rgb(180,130,255)]{tool.name}[/]")
    lines.append("")
    lines.append(f"  [bold]Description[/]")
    lines.append(f"  {tool.description}")
    lines.append("")

    # Capabilities
    caps: list[str] = []
    if tool.is_read_only:
        caps.append("read-only")
    else:
        caps.append("read-write")
    if tool.is_concurrency_safe:
        caps.append("concurrency-safe")
    lines.append(f"  [bold]Capabilities[/]  [dim]{', '.join(caps)}[/]")
    lines.append("")

    # Parameters from the input schema
    schema = tool.input_schema.model_json_schema()
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    if props:
        lines.append(f"  [bold]Parameters[/]")
        for param_name, param_info in props.items():
            req_tag = "[rgb(255,107,128)]*[/]" if param_name in required else " "
            ptype = param_info.get("type", "any")
            desc = param_info.get("description", "")
            default = param_info.get("default")
            default_str = f" [dim](default: {default})[/]" if default is not None else ""
            lines.append(
                f"    {req_tag} [bold]{param_name}[/] [dim]{ptype}[/]{default_str}"
            )
            if desc:
                lines.append(f"      [dim]{desc}[/]")
    else:
        lines.append("  [dim]No parameters[/]")

    return "\n".join(lines)


async def _show_detail_then_offer_run(tool, chat: ChatDisplay, app: GrimoireApp) -> None:
    """Show tool details, then offer to run it."""
    from rich.text import Text

    chat.write(Text(""))
    chat.write(Text.from_markup(_format_tool_detail(tool)))

    # Offer to run after viewing details (only show "Run" since we already showed details)
    action = await app.show_tool_action_picker(tool.name, actions=["run"])
    if action == "run":
        await app.run_tool_manually(tool, chat)


async def handle_tools(args: str, chat: ChatDisplay, app: GrimoireApp) -> None:
    """List available tools; select one to view details or run."""
    all_tools = app.tools.all()

    if not all_tools:
        chat.info("No tools registered.")
        return

    # If an arg was given, jump straight to detail for that tool
    if args.strip():
        target = args.strip().lower()
        match = None
        for t in all_tools:
            if t.name.lower() == target:
                match = t
                break
        if not match:
            chat.error(f"No tool found matching: {target}")
            return
        await _show_detail_then_offer_run(match, chat, app)
        return

    # No args — show interactive picker
    selected_name = await app.show_tool_picker(all_tools)
    if not selected_name:
        chat.info("No tool selected.")
        return

    tool = app.tools.get(selected_name)
    if not tool:
        return

    # Show action picker: view details or run
    action = await app.show_tool_action_picker(tool.name)
    if action == "details":
        await _show_detail_then_offer_run(tool, chat, app)
    elif action == "run":
        await app.run_tool_manually(tool, chat)
