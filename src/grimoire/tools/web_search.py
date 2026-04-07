"""WebSearch tool — search the web using DuckDuckGo."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.constants.limits import MAX_TOOL_RESULT_CHARS
from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext


class WebSearchInput(BaseModel):
    query: str = Field(description="The search query", min_length=2)
    max_results: int = Field(
        default=5,
        description="Maximum number of results to return (1-20)",
        ge=1,
        le=20,
    )


class WebSearchTool(Tool):
    name = "WebSearch"
    description = (
        "Search the web using DuckDuckGo. Returns titles, URLs, and snippets. "
        "Use this for finding documentation, API references, tutorials, or any web information."
    )
    input_schema = WebSearchInput
    is_read_only = False
    is_concurrency_safe = False

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        q = tool_input.get("query", "")[:60]
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else ""
        return ToolSummary(name="WebSearch", context=q, detail=first)

    async def call(self, tool_input: WebSearchInput, context: ToolUseContext) -> ToolResult:
        try:
            from duckduckgo_search import DDGS

            results = DDGS().text(tool_input.query, max_results=tool_input.max_results)

            if not results:
                return ToolResult(content="No results found.")

            lines = []
            for r in results:
                title = r.get("title", "")
                url = r.get("href", "")
                body = r.get("body", "")
                lines.append(f"[{title}]({url})\n{body}")

            output = f"Found {len(results)} result(s) for: {tool_input.query}\n\n"
            output += "\n\n".join(lines)

            if len(output) > MAX_TOOL_RESULT_CHARS:
                output = output[:MAX_TOOL_RESULT_CHARS] + "\n... (truncated)"

            return ToolResult(content=output)

        except Exception as e:
            return ToolResult(content=f"Search error: {e}", is_error=True)
