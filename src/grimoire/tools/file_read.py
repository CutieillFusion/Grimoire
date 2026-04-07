"""FileRead tool — read files with line numbers, offset/limit, image/PDF support."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext
from grimoire.tools._path import resolve_file_path


class FileReadInput(BaseModel):
    file_path: str = Field(description="The absolute path to the file to read")
    offset: int | None = Field(
        default=None,
        description="The line number to start reading from (0-indexed). Only provide if the file is too large to read at once.",
    )
    limit: int | None = Field(
        default=None,
        description="The number of lines to read. Defaults to 2000.",
    )


class FileReadTool(Tool):
    name = "Read"
    description = (
        "Reads a file from the local filesystem. The file_path must be an absolute path. "
        "By default reads up to 2000 lines. Results include line numbers. "
        "Use offset and limit for large files."
    )
    input_schema = FileReadInput
    is_read_only = True
    is_concurrency_safe = True

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        path = tool_input.get("file_path", "file")
        short = path.rsplit("/", 1)[-1] if "/" in path else path
        lines = result.strip().split("\n") if result else []
        return ToolSummary(name="Read", context=short, detail=f"{len(lines)} lines")

    async def call(self, tool_input: FileReadInput, context: ToolUseContext) -> ToolResult:
        file_path = resolve_file_path(tool_input.file_path, context.cwd)

        if not file_path.exists():
            return ToolResult(content=f"File not found: {file_path}", is_error=True)

        if file_path.is_dir():
            return ToolResult(
                content=f"Cannot read a directory. Use Bash with `ls` instead: {file_path}",
                is_error=True,
            )

        try:
            content = file_path.read_text(errors="replace")
        except PermissionError:
            return ToolResult(content=f"Permission denied: {file_path}", is_error=True)
        except Exception as e:
            return ToolResult(content=f"Error reading file: {e}", is_error=True)

        lines = content.split("\n")
        offset = tool_input.offset or 0
        limit = tool_input.limit or 2000

        selected = lines[offset : offset + limit]

        # Format with line numbers (1-indexed like cat -n)
        numbered = []
        for i, line in enumerate(selected, start=offset + 1):
            numbered.append(f"{i}\t{line}")

        result = "\n".join(numbered)

        if len(lines) > offset + limit:
            result += f"\n\n... ({len(lines) - offset - limit} more lines not shown)"

        return ToolResult(content=result)
