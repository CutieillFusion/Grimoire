"""FileEdit tool — exact string replacement in files."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext
from grimoire.tools._lsp_helpers import append_diagnostics
from grimoire.tools._path import resolve_file_path


class FileEditInput(BaseModel):
    file_path: str = Field(description="The absolute path to the file to modify")
    old_string: str = Field(description="The exact text to find and replace")
    new_string: str = Field(
        description="The text to replace it with (must be different from old_string)"
    )
    replace_all: bool = Field(
        default=False,
        description="Replace all occurrences of old_string (default: only first occurrence)",
    )


class FileEditTool(Tool):
    name = "Edit"
    description = (
        "Performs exact string replacements in files. "
        "The old_string must match exactly (including whitespace and indentation). "
        "The edit will fail if old_string is not found or is ambiguous (multiple matches without replace_all)."
    )
    input_schema = FileEditInput

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        path = tool_input.get("file_path", "file")
        short = path.rsplit("/", 1)[-1] if "/" in path else path
        preview = []
        if result and not is_error:
            lines = result.strip().split("\n")
            preview = lines[:4]
            remaining = len(lines) - 4
            if remaining > 0:
                preview.append(f"… +{remaining} lines")
        return ToolSummary(name="Update", context=short, preview_lines=preview)

    async def call(self, tool_input: FileEditInput, context: ToolUseContext) -> ToolResult:
        file_path = resolve_file_path(tool_input.file_path, context.cwd)

        if not file_path.exists():
            return ToolResult(content=f"File not found: {file_path}", is_error=True)

        if tool_input.old_string == tool_input.new_string:
            return ToolResult(
                content="old_string and new_string are identical — no change needed.",
                is_error=True,
            )

        try:
            content = file_path.read_text()
        except Exception as e:
            return ToolResult(content=f"Error reading file: {e}", is_error=True)

        count = content.count(tool_input.old_string)

        if count == 0:
            # Try to give a helpful message
            return ToolResult(
                content=f"old_string not found in {file_path}. Make sure the string matches exactly, including whitespace.",
                is_error=True,
            )

        if count > 1 and not tool_input.replace_all:
            return ToolResult(
                content=f"old_string found {count} times in {file_path}. Use replace_all=true to replace all occurrences, or provide more context to make the match unique.",
                is_error=True,
            )

        if tool_input.replace_all:
            new_content = content.replace(tool_input.old_string, tool_input.new_string)
        else:
            new_content = content.replace(tool_input.old_string, tool_input.new_string, 1)

        try:
            file_path.write_text(new_content)
        except Exception as e:
            return ToolResult(content=f"Error writing file: {e}", is_error=True)

        replacements = count if tool_input.replace_all else 1
        base_msg = f"Successfully edited {file_path} ({replacements} replacement{'s' if replacements > 1 else ''})"
        content = await append_diagnostics(str(file_path), context, base_msg)
        return ToolResult(content=content)
