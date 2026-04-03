"""Grimoire tool implementations — register all tools here."""

from grimoire.core.tool import ToolRegistry


def create_tool_registry() -> ToolRegistry:
    """Create and populate the tool registry with all available tools."""
    from grimoire.tools.ask_user import AskUserTool
    from grimoire.tools.bash import BashTool
    from grimoire.tools.exit_pair_mode import ExitPairModeTool
    from grimoire.tools.exit_plan_mode import ExitPlanModeTool
    from grimoire.tools.file_edit import FileEditTool
    from grimoire.tools.file_read import FileReadTool
    from grimoire.tools.file_write import FileWriteTool
    from grimoire.tools.glob_tool import GlobTool
    from grimoire.tools.grep_tool import GrepTool

    registry = ToolRegistry()
    registry.register(FileReadTool())
    registry.register(FileWriteTool())
    registry.register(FileEditTool())
    registry.register(BashTool())
    registry.register(GlobTool())
    registry.register(GrepTool())
    registry.register(AskUserTool())
    registry.register(ExitPairModeTool())
    registry.register(ExitPlanModeTool())

    return registry
