"""GetSnippet tool — retrieve source code for a specific symbol."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class GetSnippetInput(BaseModel):
    node_id: int | None = Field(
        default=None,
        description="Node ID from a SymbolSearch result. Preferred over name lookup.",
    )
    name: str | None = Field(
        default=None,
        description="Symbol name to look up (if node_id not provided). Uses first match.",
    )
    file_path: str | None = Field(
        default=None,
        description="Disambiguate name lookup by file path (substring match).",
    )
    context_lines: int = Field(
        default=0,
        description="Number of extra lines to include above and below the symbol.",
    )


class GetSnippetTool(Tool):
    name = "GetSnippet"
    description = (
        "Retrieve the source code for a specific symbol from the knowledge graph. "
        "Use node_id from SymbolSearch for precise lookup, or search by name. "
        "Returns the source code with line numbers."
    )
    input_schema = GetSnippetInput
    is_read_only = True
    is_concurrency_safe = True

    async def call(self, tool_input: GetSnippetInput, context: ToolUseContext) -> ToolResult:
        from grimoire.services.kg_store import db_exists, get_node_by_id, open_db, search_nodes

        project_root = Path(context.cwd)

        if not db_exists(project_root):
            return ToolResult(
                content="No index found. Run IndexSync first to build the knowledge graph.",
                is_error=True,
            )

        with open_db(project_root) as conn:
            node = None
            if tool_input.node_id is not None:
                node = get_node_by_id(conn, tool_input.node_id)
            elif tool_input.name:
                results = search_nodes(
                    conn,
                    name_pattern=tool_input.name,
                    file_pattern=tool_input.file_path,
                    limit=1,
                )
                if results:
                    node = results[0]

        if node is None:
            return ToolResult(content="Symbol not found.", is_error=True)

        # Read the source file from disk
        source_path = project_root / node.file_path
        if not source_path.is_file():
            return ToolResult(content=f"Source file not found: {node.file_path}", is_error=True)

        try:
            lines = source_path.read_text(errors="replace").splitlines()
        except (PermissionError, OSError) as e:
            return ToolResult(content=f"Cannot read file: {e}", is_error=True)

        # Extract the relevant line range (1-indexed to 0-indexed)
        start = max(0, node.start_line - 1 - tool_input.context_lines)
        end = min(len(lines), node.end_line + tool_input.context_lines)

        snippet_lines = []
        for i in range(start, end):
            snippet_lines.append(f"{i + 1:>6}\t{lines[i]}")

        header = f"# {node.kind} {node.name} in {node.file_path}:{node.start_line}-{node.end_line}"
        return ToolResult(content=header + "\n" + "\n".join(snippet_lines))
