"""FileWrite tool — create or overwrite files."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext
from grimoire.tools._lsp_helpers import append_diagnostics
from grimoire.tools._path import resolve_file_path


class FileWriteInput(BaseModel):
    file_path: str = Field(description="The absolute path to the file to write")
    content: str = Field(description="The content to write to the file")


class FileWriteTool(Tool):
    name = "Write"
    description = (
        "Writes content to a file, creating it if it doesn't exist or overwriting if it does. "
        "The file_path must be an absolute path. Parent directories are created automatically."
    )
    input_schema = FileWriteInput

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        path = tool_input.get("file_path", "file")
        short = path.rsplit("/", 1)[-1] if "/" in path else path
        content = tool_input.get("content", "")
        n = content.count("\n") + 1
        return ToolSummary(name="Write", context=short, detail=f"{n} lines")

    async def call(self, tool_input: FileWriteInput, context: ToolUseContext) -> ToolResult:
        file_path = resolve_file_path(tool_input.file_path, context.cwd)

        try:
            # Create parent directories if needed
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(tool_input.content)

            size = len(tool_input.content)
            lines = tool_input.content.count("\n") + 1
            base_msg = f"Successfully wrote {size} bytes ({lines} lines) to {file_path}"
            content = await append_diagnostics(str(file_path), context, base_msg)
            return ToolResult(content=content)
        except PermissionError:
            return ToolResult(content=f"Permission denied: {file_path}", is_error=True)
        except Exception as e:
            return ToolResult(content=f"Error writing file: {e}", is_error=True)
