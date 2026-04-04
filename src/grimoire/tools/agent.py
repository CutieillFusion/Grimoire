"""Agent tool — allows the main agent to spawn sub-agents."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext

if TYPE_CHECKING:
    from grimoire.core.agent_def import AgentRegistry
    from grimoire.core.tool import ToolRegistry
    from grimoire.providers.base import LLMProvider


class AgentToolInput(BaseModel):
    """Input schema for the Agent tool."""

    prompt: str = Field(description="The task for the agent to perform")
    description: str = Field(
        default="",
        description="A short (3-5 word) description of the task",
    )
    agent_type: str | None = Field(
        default=None,
        description="Which agent type to use. If omitted, defaults to 'general'.",
    )
    model: str | None = Field(
        default=None,
        description="Optional model override (e.g. 'haiku', 'sonnet', 'opus')",
    )
    run_in_background: bool = Field(
        default=False,
        description="Set to true to run this agent in the background",
    )


class AgentTool(Tool):
    """Launch a sub-agent to handle a task autonomously.

    Sub-agents get their own conversation context, tool set, and optionally
    a different model. They run to completion and return their final result.
    """

    name = "Agent"
    description = ""  # set dynamically via configure()
    input_schema = AgentToolInput
    is_read_only = False
    is_concurrency_safe = False

    def __init__(self) -> None:
        self._agent_registry: AgentRegistry | None = None
        self._parent_provider: LLMProvider | None = None
        self._parent_tools: ToolRegistry | None = None
        self._parent_context: ToolUseContext | None = None

    def configure(
        self,
        agent_registry: AgentRegistry,
        parent_provider: LLMProvider,
        parent_tools: ToolRegistry,
        parent_context: ToolUseContext,
    ) -> None:
        """Late-binding configuration — called before each query loop.

        The Agent tool needs runtime dependencies that aren't available at
        registration time (parent provider, tools, context). This method
        is called by app.py/_run_query() before each invocation.
        """
        self._agent_registry = agent_registry
        self._parent_provider = parent_provider
        self._parent_tools = parent_tools
        self._parent_context = parent_context

        # Update the tool description to list available agents
        agents_desc = agent_registry.available_descriptions()
        self.description = (
            "Launch a sub-agent to handle a complex task autonomously. "
            "Each agent gets its own conversation context and tool set. "
            "The agent runs to completion and returns its final result.\n\n"
            "Available agent types:\n"
            f"{agents_desc}\n\n"
            "Guidelines:\n"
            "- Provide a detailed prompt with all context the agent needs\n"
            "- The agent starts fresh — it cannot see your conversation history\n"
            "- Use 'explore' for quick codebase searches, 'general' for multi-step work\n"
            "- Use run_in_background=true for tasks you don't need to wait for"
        )

    async def call(self, tool_input: BaseModel, context: ToolUseContext) -> ToolResult:
        if not self._agent_registry or not self._parent_provider:
            return ToolResult(
                content="Agent tool is not configured. This is a bug.",
                is_error=True,
            )

        assert isinstance(tool_input, AgentToolInput)

        # Resolve agent type
        agent_name = tool_input.agent_type or "general"
        agent_def = self._agent_registry.get(agent_name)
        if not agent_def:
            available = ", ".join(a.name for a in self._agent_registry.all())
            return ToolResult(
                content=f"Unknown agent type '{agent_name}'. Available: {available}",
                is_error=True,
            )

        # Apply model override from tool input
        if tool_input.model:
            from dataclasses import replace

            agent_def = replace(agent_def, model=tool_input.model)

        desc = tool_input.description or agent_name

        # Determine sync vs async
        is_async = tool_input.run_in_background or agent_def.background

        from grimoire.agents.runner import run_agent_async, run_agent_sync

        if is_async:
            agent_id = await run_agent_async(
                agent_def=agent_def,
                prompt=tool_input.prompt,
                description=desc,
                parent_provider=self._parent_provider,
                parent_tools=self._parent_tools,
                parent_context=self._parent_context,
            )
            return ToolResult(
                content=(
                    f"Background agent '{agent_name}' launched (id: {agent_id}).\n"
                    f"Task: {desc}\n"
                    "You will be notified automatically via an <agent-notification> "
                    "message when it completes. Do NOT try to check on it manually — "
                    "just continue with other work and the notification will appear."
                ),
                metadata={
                    "agent_type": "async_launch",
                    "agent_name": agent_name,
                    "agent_id": agent_id,
                    "description": desc,
                },
            )
        else:
            result = await run_agent_sync(
                agent_def=agent_def,
                prompt=tool_input.prompt,
                description=desc,
                parent_provider=self._parent_provider,
                parent_tools=self._parent_tools,
                parent_context=self._parent_context,
            )
            from grimoire.agents.runner import fmt_tokens

            return ToolResult(
                content=(
                    f"Agent '{result.agent_name}' completed "
                    f"({result.tool_uses} tool uses, "
                    f"{fmt_tokens(result.total_tokens)} tokens, "
                    f"{result.duration_seconds:.1f}s).\n\n"
                    f"{result.text}"
                ),
                metadata={
                    "agent_type": "sync_complete",
                    "agent_name": result.agent_name,
                    "description": result.description,
                    "tool_uses": result.tool_uses,
                    "total_tokens": result.total_tokens,
                    "duration_seconds": result.duration_seconds,
                    "model": result.model,
                    "text": result.text,
                },
            )
