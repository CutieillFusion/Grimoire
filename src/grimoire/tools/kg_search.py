"""SymbolSearch tool — search the knowledge graph for symbols."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class SymbolSearchInput(BaseModel):
    query: str | None = Field(
        default=None,
        description="Symbol name to search for (substring match). e.g. 'Tool', 'parse_file'",
    )
    kind: str | None = Field(
        default=None,
        description="Filter by kind: 'function', 'class', or 'method'",
    )
    file_pattern: str | None = Field(
        default=None,
        description="Filter by file path pattern (substring match). e.g. 'tools/', 'core/'",
    )
    limit: int = Field(
        default=50,
        description="Maximum number of results to return",
    )


class SymbolSearchTool(Tool):
    name = "SymbolSearch"
    description = (
        "Search the project knowledge graph for symbols (functions, classes, methods) "
        "by name, kind, or file location. Returns symbol names, locations, and signatures. "
        "Run IndexSync first if the index doesn't exist yet."
    )
    input_schema = SymbolSearchInput
    is_read_only = True
    is_concurrency_safe = True

    async def call(self, tool_input: SymbolSearchInput, context: ToolUseContext) -> ToolResult:
        from grimoire.services.kg_store import db_exists, open_db, search_nodes

        project_root = Path(context.cwd)

        if not db_exists(project_root):
            return ToolResult(
                content="No index found. Run IndexSync first to build the knowledge graph.",
                is_error=True,
            )

        with open_db(project_root) as conn:
            results = search_nodes(
                conn,
                name_pattern=tool_input.query,
                kind=tool_input.kind,
                file_pattern=tool_input.file_pattern,
                limit=tool_input.limit,
            )

        if not results:
            return ToolResult(content="No symbols found matching the query.")

        lines = [f"Found {len(results)} symbol(s):", ""]
        for r in results:
            loc = f"{r.file_path}:{r.start_line}-{r.end_line}"
            sig = f"  {r.signature}" if r.signature else ""
            parent = f" ({r.parent_name})" if r.parent_name else ""
            lines.append(f"  {r.kind:<8} {r.name}{parent}  {loc}{sig}")

        return ToolResult(content="\n".join(lines))
