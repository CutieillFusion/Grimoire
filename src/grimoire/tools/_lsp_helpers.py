"""Shared LSP diagnostic helpers for file mutation tools."""

from __future__ import annotations

from grimoire.core.tool import ToolUseContext


async def append_diagnostics(path: str, context: ToolUseContext, base_result: str) -> str:
    """Append LSP diagnostics to a tool result string.

    Returns base_result unchanged if no LSP manager, no server for
    this file type, no diagnostics, or any error (graceful degradation).
    """
    if not context.lsp_manager:
        return base_result
    try:
        diag_text = await context.lsp_manager.get_diagnostics_after_change(path)
        if diag_text:
            return base_result + diag_text
    except Exception:
        pass
    return base_result
