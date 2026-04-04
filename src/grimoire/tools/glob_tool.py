"""Glob tool — find files by pattern."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext
from grimoire.tools._path import resolve_file_path, should_ignore_path

MAX_RESULTS = 100


class GlobInput(BaseModel):
    pattern: str = Field(description="The glob pattern to match files against (e.g., '**/*.py')")
    path: str | None = Field(
        default=None,
        description="The directory to search in. Defaults to current working directory.",
    )


class GlobTool(Tool):
    name = "Glob"
    description = (
        "Fast file pattern matching tool. "
        "Supports glob patterns like '**/*.py' or 'src/**/*.ts'. "
        "Returns matching file paths sorted by modification time."
    )
    input_schema = GlobInput
    is_read_only = True
    is_concurrency_safe = True

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else "Glob search"
        return ToolSummary(label="Glob", detail=first)

    async def call(self, tool_input: GlobInput, context: ToolUseContext) -> ToolResult:
        if tool_input.path:
            search_dir = resolve_file_path(tool_input.path, context.cwd)
        else:
            search_dir = Path(context.cwd)

        if not search_dir.exists():
            return ToolResult(content=f"Directory not found: {search_dir}", is_error=True)

        start = time.monotonic()

        try:
            matches = []
            for p in search_dir.glob(tool_input.pattern):
                if p.is_file():
                    if should_ignore_path(p):
                        continue
                    matches.append(p)

            # Sort by modification time (most recent first)
            matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)

            duration_ms = (time.monotonic() - start) * 1000
            truncated = len(matches) > MAX_RESULTS
            display = matches[:MAX_RESULTS]

            # Show relative paths
            filenames = []
            for p in display:
                try:
                    filenames.append(str(p.relative_to(search_dir)))
                except ValueError:
                    filenames.append(str(p))

            result_lines = [
                f"Found {len(matches)} file(s) in {duration_ms:.0f}ms",
            ]
            if truncated:
                result_lines[0] += f" (showing first {MAX_RESULTS})"
            result_lines.append("")
            result_lines.extend(filenames)

            return ToolResult(content="\n".join(result_lines))

        except Exception as e:
            return ToolResult(content=f"Glob error: {e}", is_error=True)
