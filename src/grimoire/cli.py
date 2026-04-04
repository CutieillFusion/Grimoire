"""Grimoire CLI entrypoint.

Usage:
    grim              — Launch the interactive TUI
    grim --version    — Show version
    grim -p "prompt"  — Run a single prompt (non-interactive)
    grim --login      — Authenticate via OAuth
    grim --logout     — Clear stored credentials
    grim --status     — Show auth status
"""

from __future__ import annotations

import asyncio
import os

import typer

from grimoire import __version__
from grimoire.constants.identity import PRODUCT_NAME

app = typer.Typer(
    name="grim",
    help=f"{PRODUCT_NAME} — Your AI coding spellbook for the terminal.",
    add_completion=False,
    no_args_is_help=False,
)


@app.command()
def main(
    prompt: str | None = typer.Option(
        None, "-p", "--prompt", help="Run a single prompt non-interactively"
    ),
    model: str | None = typer.Option(None, "-m", "--model", help="Override the model to use"),
    permission_mode: str | None = typer.Option(
        None,
        "--permission-mode",
        help="Initial permission mode (default, 'accept edits', plan, pair, auto)",
    ),
    version: bool = typer.Option(False, "-v", "--version", help="Show version and exit"),
    login: bool = typer.Option(False, "--login", help="Authenticate via OAuth (opens browser)"),
    logout: bool = typer.Option(False, "--logout", help="Clear stored OAuth credentials"),
    status: bool = typer.Option(False, "--status", help="Show current authentication status"),
) -> None:
    """Launch Grimoire."""
    if version:
        typer.echo(f"{PRODUCT_NAME} v{__version__}")
        raise typer.Exit()

    # ── Auth commands ─────────────────────────────────────────────────────
    if login:
        _handle_login()
        raise typer.Exit()

    if logout:
        _handle_logout()
        raise typer.Exit()

    if status:
        _handle_status()
        raise typer.Exit()

    # ── Main app launch ───────────────────────────────────────────────────
    from grimoire.constants.limits import DEFAULT_MODEL
    from grimoire.constants.prompts import build_system_prompt, get_environment_info
    from grimoire.providers.anthropic import create_anthropic_provider

    from grimoire.constants.models import resolve_model

    cwd = os.getcwd()
    selected_model = resolve_model(model or os.environ.get("GRIM_MODEL", DEFAULT_MODEL))

    # Resolve auth (env var API key → OAuth Bearer token → error)
    from grimoire.services.oauth import resolve_auth

    try:
        auth = asyncio.run(resolve_auth())
    except RuntimeError as e:
        typer.echo(f"Error: {e}", err=True)
        typer.echo("Run `grim --login` to authenticate, or set ANTHROPIC_API_KEY.", err=True)
        raise typer.Exit(1) from e

    # Create provider with the correct auth type
    provider = create_anthropic_provider(
        api_key=auth.api_key,
        auth_token=auth.auth_token,
        model=selected_model,
    )

    # Build system prompt
    env_info = get_environment_info(cwd, selected_model)
    system_prompt = build_system_prompt(env_info, cwd=cwd)

    # Create tool registry with all core tools
    from grimoire.tools import create_tool_registry

    tools = create_tool_registry()

    # Create LSP manager if enabled
    from grimoire.config import load_settings

    settings = load_settings(cwd)
    lsp_manager = None
    if settings.lsp_enabled:
        from grimoire.services.lsp_manager import LspManager

        lsp_overrides: dict = {}
        for lang, server_config in settings.lsp.items():
            if not server_config.enabled:
                lsp_overrides[lang] = {"enabled": False}
            elif server_config.command:
                cmd = server_config.command
                if isinstance(cmd, str):
                    cmd = cmd.split()
                lsp_overrides[lang] = {"command": cmd}

        lsp_manager = LspManager(cwd=cwd, config_overrides=lsp_overrides)

    if prompt:
        # Non-interactive mode: run a single prompt and exit
        from grimoire.agents import create_agent_registry
        from grimoire.core.message import create_user_message
        from grimoire.core.query import QueryParams, query
        from grimoire.core.tool import ToolUseContext

        agent_registry = create_agent_registry(cwd=cwd)

        from grimoire.skills import create_skill_registry

        skill_registry = create_skill_registry(cwd=cwd)

        async def run_once() -> None:
            if lsp_manager:
                await lsp_manager.start()
            try:
                context = ToolUseContext(cwd=cwd, lsp_manager=lsp_manager)

                from grimoire.tools.agent import AgentTool

                agent_tool = tools.get("Agent")
                if isinstance(agent_tool, AgentTool):
                    agent_tool.configure(
                        agent_registry=agent_registry,
                        parent_provider=provider,
                        parent_tools=tools,
                        parent_context=context,
                    )

                # Add skill listing to system prompt
                skill_listing = skill_registry.available_descriptions()

                from grimoire.tools.skill import SkillTool

                skill_tool = tools.get("Skill")
                if isinstance(skill_tool, SkillTool):
                    skill_tool.configure(
                        skill_registry=skill_registry, skills_desc=skill_listing
                    )
                active_prompt: str | list[str] = system_prompt
                if skill_listing:
                    if isinstance(system_prompt, list):
                        active_prompt = list(system_prompt)
                    else:
                        active_prompt = [system_prompt]
                    active_prompt.append(
                        f"<system-reminder>\nAvailable skills for the Skill tool:\n"
                        f"{skill_listing}\n</system-reminder>"
                    )

                params = QueryParams(
                    messages=[create_user_message(prompt)],
                    system_prompt=active_prompt,
                    tools=tools,
                    provider=provider,
                    context=context,
                )
                async for event in query(params):
                    if event.stream_event and event.stream_event.type == "text_delta":
                        text = event.stream_event.text or ""
                        print(text, end="", flush=True)
                print()
            finally:
                if lsp_manager:
                    await lsp_manager.stop()

        asyncio.run(run_once())
    else:
        # Interactive mode: launch the Textual TUI
        from grimoire.ui.app import GrimoireApp

        app_instance = GrimoireApp(
            provider=provider,
            tools=tools,
            system_prompt=system_prompt,
            cwd=cwd,
            lsp_manager=lsp_manager,
        )

        # Apply permission mode from CLI flag or config
        if permission_mode:
            from grimoire.core.permission import PermissionMode

            try:
                app_instance.permission_mode = PermissionMode(permission_mode)
            except ValueError:
                typer.echo(
                    f"Error: Invalid permission mode '{permission_mode}'. "
                    f"Valid modes: default, accept_edits, plan, pair, auto",
                    err=True,
                )
                raise typer.Exit(1)

        app_instance.run(mouse=False)


def _handle_login() -> None:
    """Run the OAuth login flow."""
    from grimoire.services.oauth import get_auth_status, login

    # Check if already authenticated
    auth = get_auth_status()
    if auth["authenticated"] and auth.get("method") == "oauth":
        typer.echo(f"Already logged in as {auth.get('email', 'unknown')}")
        if not typer.confirm("Log in again?"):
            raise typer.Exit()

    typer.echo(f"{PRODUCT_NAME} — OAuth Login")
    typer.echo("=" * 40)

    try:
        tokens = asyncio.run(login())
        typer.echo("")
        typer.echo(typer.style("Login successful!", fg=typer.colors.GREEN, bold=True))
        if tokens.account_email:
            typer.echo(f"  Account: {tokens.account_email}")
        if tokens.subscription_type:
            typer.echo(f"  Plan: {tokens.subscription_type}")
        typer.echo("\nCredentials saved to ~/.grimoire/.credentials.json")
    except TimeoutError as e:
        typer.echo("Login timed out. Please try again.", err=True)
        raise typer.Exit(1) from e
    except Exception as e:
        typer.echo(f"Login failed: {e}", err=True)
        raise typer.Exit(1) from e


def _handle_logout() -> None:
    """Clear stored OAuth credentials."""
    from grimoire.services.oauth import clear_tokens, load_tokens

    tokens = load_tokens()
    if tokens:
        clear_tokens()
        typer.echo("Logged out. OAuth credentials cleared.")
    else:
        typer.echo("No stored credentials found.")


def _handle_status() -> None:
    """Show current authentication status."""
    from grimoire.services.oauth import get_auth_status

    auth = get_auth_status()

    if auth["authenticated"]:
        typer.echo(typer.style("Authenticated", fg=typer.colors.GREEN, bold=True))
        typer.echo(f"  Method: {auth['method']}")
        if auth.get("source"):
            typer.echo(f"  Source: {auth['source']}")
        if auth.get("email"):
            typer.echo(f"  Account: {auth['email']}")
        if auth.get("subscription"):
            typer.echo(f"  Plan: {auth['subscription']}")
    else:
        typer.echo(typer.style("Not authenticated", fg=typer.colors.RED, bold=True))
        typer.echo("  Run `grim --login` or set ANTHROPIC_API_KEY")


def run() -> None:
    """Entry point for the `grim` console script."""
    app()
