"""Diagnostics tool — query LSP diagnostics on demand."""

from __future__ import annotations

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class DiagnosticsInput(BaseModel):
    file_path: str | None = Field(
        default=None,
        description="Optional file path to get diagnostics for. If omitted, returns diagnostics for all files.",
    )


class DiagnosticsTool(Tool):
    name = "Diagnostics"
    description = (
        "Get compiler/linter diagnostics (errors and warnings) from language servers. "
        "Use this to check for errors after making changes, or to see all current issues in the project. "
        "Optionally specify a file path to get diagnostics for just that file."
    )
    input_schema = DiagnosticsInput
    is_read_only = True
    is_concurrency_safe = True

    async def call(self, tool_input: DiagnosticsInput, context: ToolUseContext) -> ToolResult:
        if not context.lsp_manager:
            return ToolResult(
                content="LSP diagnostics not available (no language servers running).",
                is_error=False,
            )

        try:
            if tool_input.file_path:
                from grimoire.tools._path import resolve_file_path

                path = resolve_file_path(tool_input.file_path, context.cwd)
                result = context.lsp_manager.get_diagnostics(str(path))
            else:
                result = context.lsp_manager.get_diagnostics()

            active = context.lsp_manager.active_servers
            header = f"Active language servers: {', '.join(active) if active else 'none'}\n\n"
            return ToolResult(content=header + result)
        except Exception as e:
            return ToolResult(content=f"Error fetching diagnostics: {e}", is_error=True)
