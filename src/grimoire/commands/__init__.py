"""Grimoire slash commands — register all commands here."""

from grimoire.commands.registry import CommandRegistry


def create_command_registry() -> CommandRegistry:
    """Create and populate the command registry with all available commands."""
    from grimoire.commands.commit import handle_commit
    from grimoire.commands.compact import handle_compact
    from grimoire.commands.context import handle_context
    from grimoire.commands.cost import handle_cost
    from grimoire.commands.diff import handle_diff
    from grimoire.commands.init_cmd import handle_init
    from grimoire.commands.lsp import handle_lsp
    from grimoire.commands.model import handle_model
    from grimoire.commands.pair import handle_pair
    from grimoire.commands.plan import handle_plan
    from grimoire.commands.resume import handle_resume
    from grimoire.commands.review import handle_review
    from grimoire.commands.tools import handle_tools
    from grimoire.commands.usage import handle_usage

    registry = CommandRegistry()

    registry.register("compact", "Summarize conversation to free context window", handle_compact)
    registry.register("model", "Switch the active model (usage: /model <name>)", handle_model)
    registry.register("diff", "Show uncommitted git changes", handle_diff)
    registry.register("commit", "Create a git commit with LLM-generated message", handle_commit)
    registry.register(
        "review", "Code review of changes or a PR (usage: /review [pr#])", handle_review
    )
    registry.register("init", "Generate a GRIMOIRE.md for this project", handle_init)
    registry.register("lsp", "Show LSP language server status", handle_lsp)
    registry.register("context", "Show context window token usage", handle_context)
    registry.register("cost", "Show session cost and token usage", handle_cost)
    registry.register("pair", "Enter/exit pair mode (read-only investigation)", handle_pair)
    registry.register("plan", "Enter/exit plan mode (usage: /plan [show|exit])", handle_plan)
    registry.register("resume", "Restore a previous session (usage: /resume [id])", handle_resume)
    registry.register("tools", "Browse available tools and their details", handle_tools)
    registry.register("usage", "Show account rate limit utilization", handle_usage)

    return registry
