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
    from grimoire.tools.task_create import TaskCreateTool
    from grimoire.tools.task_get import TaskGetTool
    from grimoire.tools.task_list import TaskListTool
    from grimoire.tools.task_update import TaskUpdateTool
    from grimoire.tools.kg_overview import ArchOverviewTool
    from grimoire.tools.kg_search import SymbolSearchTool
    from grimoire.tools.kg_snippet import GetSnippetTool
    from grimoire.tools.kg_sync import IndexSyncTool
    from grimoire.tools.diagnostics import DiagnosticsTool
    from grimoire.tools.agent import AgentTool
    from grimoire.tools.skill import SkillTool
    from grimoire.tools.web_fetch import WebFetchTool
    from grimoire.tools.web_search import WebSearchTool

    registry = ToolRegistry()
    registry.register(FileReadTool())
    registry.register(FileWriteTool())
    registry.register(FileEditTool())
    registry.register(BashTool())
    registry.register(GlobTool())
    registry.register(GrepTool())
    registry.register(WebSearchTool())
    registry.register(WebFetchTool())
    registry.register(TaskCreateTool())
    registry.register(TaskGetTool())
    registry.register(TaskListTool())
    registry.register(TaskUpdateTool())
    registry.register(IndexSyncTool())
    registry.register(SymbolSearchTool())
    registry.register(GetSnippetTool())
    registry.register(ArchOverviewTool())
    registry.register(DiagnosticsTool())
    registry.register(AskUserTool())
    registry.register(ExitPairModeTool())
    registry.register(ExitPlanModeTool())
    registry.register(AgentTool())
    registry.register(SkillTool())

    return registry
