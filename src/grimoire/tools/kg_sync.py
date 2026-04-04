"""IndexSync tool — trigger a re-index of the project's knowledge graph."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class IndexSyncInput(BaseModel):
    force: bool = Field(
        default=False,
        description="If True, delete the existing index and re-index all files. Default: incremental.",
    )


class IndexSyncTool(Tool):
    name = "IndexSync"
    description = (
        "Index or re-index the project's source code into a local knowledge graph. "
        "Uses incremental hashing — only re-parses changed files. "
        "Call this before using SymbolSearch, GetSnippet, or ArchOverview if the index may be stale."
    )
    input_schema = IndexSyncInput
    is_read_only = False
    is_concurrency_safe = False

    async def call(self, tool_input: IndexSyncInput, context: ToolUseContext) -> ToolResult:
        from grimoire.services.kg_indexer import sync_project
        from grimoire.services.kg_store import _db_path

        project_root = Path(context.cwd)

        if tool_input.force:
            db = _db_path(project_root)
            if db.exists():
                db.unlink()

        try:
            result = sync_project(project_root)
        except Exception as e:
            return ToolResult(content=f"Indexing failed: {e}", is_error=True)

        parts = [
            f"Indexed {result.files_added + result.files_updated + result.files_removed} file(s)",
            f"({result.files_added} added, {result.files_updated} updated, {result.files_removed} removed).",
            f"{result.total_nodes} symbols found.",
        ]
        if result.errors:
            parts.append(f"\n{len(result.errors)} error(s):")
            for err in result.errors[:10]:
                parts.append(f"  - {err}")

        return ToolResult(content=" ".join(parts[:3]) + ("".join(parts[3:]) if len(parts) > 3 else ""))
