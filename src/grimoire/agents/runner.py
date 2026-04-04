"""Agent execution engine — sync and async sub-agent runners."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import uuid4

from grimoire import __version__
from grimoire.agents.tool_filter import filter_tools_for_agent
from grimoire.constants.identity import CLAUDE_CODE_PREFIX
from grimoire.constants.models import resolve_model
from grimoire.constants.prompts import _build_attribution_header
from grimoire.core.agent_def import AgentDefinition
from grimoire.core.message import AssistantMessage, UserMessage, extract_text
from grimoire.core.query import QueryParams, query
from grimoire.core.tool import ToolRegistry, ToolUseContext

if TYPE_CHECKING:
    from grimoire.providers.base import LLMProvider

logger = logging.getLogger(__name__)

# Cached providers keyed by (api_key, auth_token, model) to avoid creating
# duplicate HTTP clients for the same model across agent invocations.
_provider_cache: dict[tuple, LLMProvider] = {}


@dataclass
class AgentResult:
    """Result returned by a sub-agent run."""

    text: str
    agent_name: str
    description: str
    total_turns: int
    tool_uses: int
    total_tokens: int
    duration_seconds: float
    model: str


_pending_notifications: asyncio.Queue[str] = asyncio.Queue()
_launch_semaphore = asyncio.Semaphore(2)
_background_tasks: set[asyncio.Task] = set()


def drain_notifications() -> list[str]:
    """Non-blocking drain of all pending async agent notifications."""
    notifications: list[str] = []
    while True:
        try:
            notifications.append(_pending_notifications.get_nowait())
        except asyncio.QueueEmpty:
            break
    return notifications


# ── Sync runner ──────────────────────────────────────────────────────────

async def run_agent_sync(
    agent_def: AgentDefinition,
    prompt: str,
    description: str,
    parent_provider: LLMProvider,
    parent_tools: ToolRegistry,
    parent_context: ToolUseContext,
) -> AgentResult:
    """Run a sub-agent synchronously — blocks until the agent finishes."""
    return await _run_agent(
        agent_def, prompt, description,
        parent_provider, parent_tools, parent_context,
        is_async=False,
    )


# ── Async runner ─────────────────────────────────────────────────────────

async def run_agent_async(
    agent_def: AgentDefinition,
    prompt: str,
    description: str,
    parent_provider: LLMProvider,
    parent_tools: ToolRegistry,
    parent_context: ToolUseContext,
) -> str:
    """Launch a sub-agent in the background — returns immediately with an agent_id.

    When the agent completes, a notification is enqueued for the parent to pick up.
    A semaphore limits concurrent background API calls to avoid rate-limit stampedes.
    """
    agent_id = f"agent-{uuid4().hex[:8]}"

    async def _run() -> None:
        async with _launch_semaphore:
            try:
                result = await _run_agent(
                    agent_def, prompt, description,
                    parent_provider, parent_tools, parent_context,
                    is_async=True,
                )
                notification = (
                    f"Background agent '{agent_def.name}' (id: {agent_id}) completed "
                    f"in {result.duration_seconds:.1f}s "
                    f"({result.tool_uses} tool uses, {fmt_tokens(result.total_tokens)} tokens, "
                    f"model: {result.model}).\n\n"
                    f"Result:\n{result.text}"
                )
            except Exception as e:
                logger.exception("Background agent '%s' failed", agent_def.name)
                notification = (
                    f"Background agent '{agent_def.name}' (id: {agent_id}) failed.\n\n"
                    f"Error: {e}"
                )
        await _pending_notifications.put(notification)

    task = asyncio.create_task(_run())
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return agent_id


# ── Core execution ───────────────────────────────────────────────────────

async def _run_agent(
    agent_def: AgentDefinition,
    prompt: str,
    description: str,
    parent_provider: LLMProvider,
    parent_tools: ToolRegistry,
    parent_context: ToolUseContext,
    is_async: bool = False,
) -> AgentResult:
    """Core agent runner used by both sync and async paths."""
    start = time.monotonic()
    provider = _resolve_provider(agent_def, parent_provider)
    tools = filter_tools_for_agent(parent_tools, agent_def, is_async=is_async)
    context = _create_agent_context(agent_def, parent_context)

    # OAuth billing attribution header is required, otherwise 1P requests get rejected.
    system_prompt = [
        _build_attribution_header(),
        CLAUDE_CODE_PREFIX,
        agent_def.system_prompt,
    ]

    params = QueryParams(
        messages=[UserMessage(content=prompt)],
        system_prompt=system_prompt,
        tools=tools,
        provider=provider,
        context=context,
        max_turns=agent_def.max_turns,
    )

    last_text = ""
    turns = 0
    tool_uses = 0
    total_tokens = 0

    async for event in query(params):
        if event.type == "tool_result":
            tool_uses += 1
        elif event.type == "turn_complete":
            turns += 1
        elif event.type == "done":
            if event.message and isinstance(event.message, AssistantMessage):
                last_text = extract_text(event.message)
            if event.all_messages:
                total_tokens = _count_tokens(event.all_messages)

    return AgentResult(
        text=last_text or "(Agent produced no text output)",
        agent_name=agent_def.name,
        description=description,
        total_turns=turns,
        tool_uses=tool_uses,
        total_tokens=total_tokens,
        duration_seconds=time.monotonic() - start,
        model=provider.model,
    )


# ── Helpers ──────────────────────────────────────────────────────────────

def _resolve_provider(
    agent_def: AgentDefinition,
    parent_provider: LLMProvider,
) -> LLMProvider:
    """Resolve the LLM provider for a sub-agent, caching by model."""
    if not agent_def.model:
        return parent_provider

    resolved_model = resolve_model(agent_def.model)
    if resolved_model == parent_provider.model:
        return parent_provider

    cache_key = (parent_provider.config.api_key, parent_provider.config.auth_token, resolved_model)
    cached = _provider_cache.get(cache_key)
    if cached:
        return cached

    from grimoire.providers.anthropic import create_anthropic_provider

    provider = create_anthropic_provider(
        api_key=parent_provider.config.api_key,
        auth_token=parent_provider.config.auth_token,
        model=resolved_model,
    )
    _provider_cache[cache_key] = provider
    return provider


def _create_agent_context(
    agent_def: AgentDefinition,
    parent_context: ToolUseContext,
) -> ToolUseContext:
    """Create an isolated ToolUseContext for a sub-agent."""
    from grimoire.core.permission import PermissionMode

    if agent_def.permission_mode:
        try:
            mode = PermissionMode(agent_def.permission_mode)
        except ValueError:
            mode = PermissionMode.AUTO
    else:
        mode = PermissionMode.AUTO

    # Never escalate beyond parent's effective permissions
    parent_mode = parent_context.permission_mode
    if parent_mode == PermissionMode.DEFAULT:
        if mode == PermissionMode.AUTO:
            mode = PermissionMode.ACCEPT_EDITS
    elif parent_mode in (PermissionMode.PLAN, PermissionMode.PAIR):
        mode = PermissionMode.PLAN

    return ToolUseContext(
        cwd=parent_context.cwd,
        debug=parent_context.debug,
        permission_callback=None,
        permission_mode=mode,
        session_id=parent_context.session_id,
        ask_user_callback=None,
        mode_change_callback=None,
        lsp_manager=parent_context.lsp_manager,
    )


def _count_tokens(messages: list) -> int:
    """Sum input + output tokens across all assistant messages."""
    total = 0
    for msg in messages:
        if isinstance(msg, AssistantMessage) and msg.usage:
            total += msg.usage.input_tokens + msg.usage.output_tokens
    return total


def fmt_tokens(n: int) -> str:
    """Format a token count for display (e.g. 119400 -> '119.4k')."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)
