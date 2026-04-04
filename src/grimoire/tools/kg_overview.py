"""ArchOverview tool — high-level project architecture summary."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class ArchOverviewInput(BaseModel):
    pass  # No inputs needed


class ArchOverviewTool(Tool):
    name = "ArchOverview"
    description = (
        "Get a high-level architecture overview of the project from the knowledge graph. "
        "Shows file counts by language, symbol counts by kind, and the most symbol-dense files. "
        "Run IndexSync first if the index doesn't exist yet."
    )
    input_schema = ArchOverviewInput
    is_read_only = True
    is_concurrency_safe = True

    async def call(self, tool_input: ArchOverviewInput, context: ToolUseContext) -> ToolResult:
        from grimoire.services.kg_store import db_exists, get_project_summary, open_db

        project_root = Path(context.cwd)

        if not db_exists(project_root):
            return ToolResult(
                content="No index found. Run IndexSync first to build the knowledge graph.",
                is_error=True,
            )

        with open_db(project_root) as conn:
            summary = get_project_summary(conn)

        total_files = summary["total_files"]
        total_nodes = summary["total_nodes"]
        nodes_by_kind = summary["nodes_by_kind"]
        files_by_language = summary["files_by_language"]
        symbols_by_language = summary["symbols_by_language"]
        top_files = summary["top_files"]

        num_languages = len(files_by_language)

        lines = ["# Project Architecture Overview", ""]

        # Summary
        kind_parts = ", ".join(f"{count} {kind}s" for kind, count in nodes_by_kind.items())
        lines.append("## Summary")
        lines.append(f"- {total_files} indexed files across {num_languages} language(s)")
        if kind_parts:
            lines.append(f"- {total_nodes} symbols: {kind_parts}")
        else:
            lines.append(f"- {total_nodes} symbols")
        lines.append("")

        # Languages
        if files_by_language:
            lines.append("## Languages")
            for lang, file_count in files_by_language.items():
                sym_count = symbols_by_language.get(lang, 0)
                lines.append(f"- {lang}: {file_count} files, {sym_count} symbols")
            lines.append("")

        # Top files
        if top_files:
            lines.append("## Most Symbol-Dense Files")
            for i, (fpath, count) in enumerate(top_files, 1):
                lines.append(f"{i:>3}. {fpath} — {count} symbols")
            lines.append("")

        return ToolResult(content="\n".join(lines))
