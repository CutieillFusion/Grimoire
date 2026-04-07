"""Tool base class and registry — the extensibility layer."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel


@dataclass
class ToolSummary:
    """Structured data for UI rendering of a tool invocation.

    Rendered as: ● **name**(context) detail
    """

    name: str  # bold part — e.g. "Read", "Bash", "Update"
    context: str = ""  # parenthesized part — e.g. "file.py", "git status"
    detail: str = ""  # dim suffix — e.g. "42 lines"
    preview_lines: list[str] = field(default_factory=list)


class ToolResult(BaseModel):
    """The result of a tool execution."""

    content: str
    is_error: bool = False
    metadata: dict[str, Any] | None = None  # optional structured data for UI rendering


class PermissionResult(BaseModel):
    """Result of a permission check."""

    allowed: bool = True
    reason: str | None = None
    warning: str | None = None  # Informational warning for the UI (e.g., destructive command)


class Tool(ABC):
    """Base class for all Grimoire tools.

    Each tool must define:
    - name: unique identifier sent to the API
    - description: human-readable description (also sent to API)
    - input_schema: Pydantic model class for input validation
    - call(): the actual implementation
    """

    name: str
    description: str
    input_schema: type[BaseModel]

    # Capabilities
    is_read_only: bool = False
    is_concurrency_safe: bool = False

    @abstractmethod
    async def call(self, tool_input: BaseModel, context: ToolUseContext) -> ToolResult:
        """Execute the tool with validated input."""
        ...

    async def check_permissions(
        self, tool_input: BaseModel, context: ToolUseContext
    ) -> PermissionResult:
        """Check if this tool use is allowed. Override for custom permission logic."""
        return PermissionResult(allowed=True)

    def format_summary(
        self, tool_input: dict[str, Any], result: str, is_error: bool
    ) -> ToolSummary:
        """Return structured summary data for UI rendering.

        Override in subclasses to provide tool-specific formatting.
        """
        return ToolSummary(name=self.name)

    def to_api_schema(self) -> dict[str, Any]:
        """Convert this tool to the Anthropic API tool schema format."""
        schema = self.input_schema.model_json_schema()
        # Remove Pydantic metadata fields that the API doesn't expect
        schema.pop("title", None)
        for prop in schema.get("properties", {}).values():
            prop.pop("title", None)
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": schema,
        }


class ToolUseContext:
    """Context passed to tools during execution.

    Provides access to working directory, state, and callbacks.
    """

    def __init__(
        self,
        cwd: str,
        debug: bool = False,
        permission_callback: Any | None = None,
        permission_mode: Any | None = None,
        session_id: str | None = None,
        ask_user_callback: Any | None = None,
        mode_change_callback: Any | None = None,
        lsp_manager: Any | None = None,
    ):
        self.cwd = cwd
        self.debug = debug
        self.permission_callback = permission_callback
        self.permission_mode = permission_mode
        self.session_id = session_id
        self.ask_user_callback = ask_user_callback
        self.mode_change_callback = mode_change_callback
        self.lsp_manager = lsp_manager


class ToolRegistry:
    """Registry of all available tools."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def to_api_schemas(self) -> list[dict[str, Any]]:
        """Convert all tools to API schema format."""
        return [tool.to_api_schema() for tool in self._tools.values()]

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools
