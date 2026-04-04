"""Grep tool — search file contents using ripgrep or Python fallback."""

from __future__ import annotations

import asyncio
import re
import shutil
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from grimoire.constants.limits import MAX_TOOL_RESULT_CHARS
from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext
from grimoire.tools._path import IGNORE_DIRS, resolve_file_path, should_ignore_path


class GrepInput(BaseModel):
    pattern: str = Field(description="The regular expression pattern to search for")
    path: str | None = Field(
        default=None,
        description="File or directory to search in. Defaults to current working directory.",
    )
    glob: str | None = Field(
        default=None,
        description="Glob pattern to filter files (e.g., '*.py', '*.{ts,tsx}')",
    )
    case_insensitive: bool = Field(
        default=False,
        alias="-i",
        description="Case insensitive search",
    )


class GrepTool(Tool):
    name = "Grep"
    description = (
        "Searches file contents using regex patterns. "
        "Uses ripgrep (rg) if available, falls back to Python re. "
        "Returns matching file paths by default."
    )
    input_schema = GrepInput
    is_read_only = True
    is_concurrency_safe = True

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        lines = result.strip().split("\n") if result else []
        first = lines[0] if lines else "Grep search"
        return ToolSummary(label="Grep", detail=first)

    async def call(self, tool_input: GrepInput, context: ToolUseContext) -> ToolResult:
        if tool_input.path:
            search_path = str(resolve_file_path(tool_input.path, context.cwd))
        else:
            search_path = context.cwd

        # Try ripgrep first
        if shutil.which("rg"):
            return await self._rg_search(tool_input, search_path)
        else:
            return await self._python_search(tool_input, search_path)

    async def _rg_search(self, tool_input: GrepInput, search_path: str) -> ToolResult:
        """Search using ripgrep."""
        cmd = ["rg", "--files-with-matches", "--no-heading"]

        if tool_input.case_insensitive:
            cmd.append("-i")

        if tool_input.glob:
            cmd.extend(["--glob", tool_input.glob])

        # Ignore common directories
        for d in IGNORE_DIRS:
            cmd.extend(["--glob", f"!{d}"])

        cmd.append(tool_input.pattern)
        cmd.append(search_path)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

            output = stdout.decode("utf-8", errors="replace").strip()

            if proc.returncode == 1:
                return ToolResult(content="No matches found.")

            if proc.returncode != 0 and proc.returncode != 1:
                err = stderr.decode("utf-8", errors="replace").strip()
                return ToolResult(content=f"rg error: {err}", is_error=True)

            if len(output) > MAX_TOOL_RESULT_CHARS:
                output = output[:MAX_TOOL_RESULT_CHARS] + "\n... (truncated)"

            # Make paths relative
            lines = output.split("\n")
            try:
                relative = [
                    str(Path(line).relative_to(search_path)) for line in lines if line.strip()
                ]
            except ValueError:
                relative = lines

            count = len(relative)
            return ToolResult(content=f"Found {count} matching file(s)\n\n" + "\n".join(relative))

        except TimeoutError:
            return ToolResult(content="Search timed out after 30s", is_error=True)
        except Exception as e:
            return ToolResult(content=f"Search error: {e}", is_error=True)

    async def _python_search(self, tool_input: GrepInput, search_path: str) -> ToolResult:
        """Fallback search using Python re."""
        flags = re.IGNORECASE if tool_input.case_insensitive else 0
        try:
            regex = re.compile(tool_input.pattern, flags)
        except re.error as e:
            return ToolResult(content=f"Invalid regex: {e}", is_error=True)

        search_root = Path(search_path)
        if search_root.is_file():
            files = [search_root]
        else:
            glob_pattern = tool_input.glob or "**/*"
            files = [
                f
                for f in search_root.glob(glob_pattern)
                if f.is_file() and not should_ignore_path(f)
            ]

        matches = []
        for f in files[:5000]:  # Cap to avoid scanning huge repos
            try:
                text = f.read_text(errors="replace")
                if regex.search(text):
                    try:
                        matches.append(str(f.relative_to(search_root)))
                    except ValueError:
                        matches.append(str(f))
            except (PermissionError, OSError):
                continue

        if not matches:
            return ToolResult(content="No matches found.")

        return ToolResult(content=f"Found {len(matches)} matching file(s)\n\n" + "\n".join(matches))
