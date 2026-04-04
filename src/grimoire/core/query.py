"""The agentic query loop — the heart of Grimoire.

This module implements the core loop that:
1. Sends messages to the LLM API (streaming)
2. Yields stream events for the UI to render live
3. When the assistant requests tool use, executes tools
4. Feeds tool results back as messages and loops
5. Stops when the assistant responds with text only (no tool calls)
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from grimoire.core.message import (
    AssistantMessage,
    Message,
    TextBlock,
    ToolUseBlock,
    Usage,
    create_tool_result_message,
    create_user_message,
    extract_tool_uses,
    messages_to_api_format,
)
from grimoire.core.tool import ToolRegistry, ToolResult, ToolUseContext
from grimoire.providers.base import LLMProvider, StreamEvent

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


@dataclass
class QueryParams:
    """Parameters for a query loop invocation."""

    messages: list[Message]
    system_prompt: str | list[str]
    tools: ToolRegistry
    provider: LLMProvider
    context: ToolUseContext
    max_turns: int = 100


@dataclass
class QueryState:
    """Mutable state carried between loop iterations."""

    messages: list[Message]
    turn_count: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0


@dataclass
class QueryEvent:
    """Events yielded by the query loop to the UI."""

    type: str  # "stream", "tool_start", "tool_result", "turn_complete", "done"
    stream_event: StreamEvent | None = None
    tool_name: str | None = None
    tool_input: dict[str, Any] | None = None
    tool_result: ToolResult | None = None
    tool_use_id: str | None = None
    message: Message | None = None
    # On "done", contains the full message list including all tool results
    all_messages: list[Message] | None = None


async def query(params: QueryParams) -> AsyncGenerator[QueryEvent]:
    """The core agentic loop.

    Yields QueryEvent objects that the UI can consume to render:
    - Streaming text as it arrives
    - Tool invocations and their results
    - Turn completion signals

    Loops until the assistant responds without requesting tools,
    or max_turns is reached.
    """
    from grimoire.agents.runner import drain_notifications
    from grimoire.services.compact import should_auto_compact

    state = QueryState(messages=list(params.messages))

    while state.turn_count < params.max_turns:
        state.turn_count += 1

        # Build the current assistant message from streaming events
        current_content: list[TextBlock | ToolUseBlock] = []
        current_text_parts: list[str] = []
        pending_tool_uses: dict[str, dict[str, Any]] = {}  # id -> {name, input_json_parts}
        usage = Usage()

        # Stream the API response
        api_messages = messages_to_api_format(state.messages)
        async for event in params.provider.stream(
            messages=api_messages,
            system_prompt=params.system_prompt,
            tools=params.tools.to_api_schemas() if len(params.tools) > 0 else None,
        ):
            # Forward stream events to the UI
            yield QueryEvent(type="stream", stream_event=event)

            match event.type:
                case "text_delta":
                    if event.text:
                        current_text_parts.append(event.text)

                case "tool_use_start":
                    # Flush any accumulated text before the tool use
                    if current_text_parts:
                        current_content.append(TextBlock(text="".join(current_text_parts)))
                        current_text_parts = []
                    # Start tracking this tool use
                    if event.tool_use_id and event.tool_name:
                        pending_tool_uses[event.tool_use_id] = {
                            "name": event.tool_name,
                            "input_json_parts": [],
                        }

                case "tool_use_delta":
                    if (
                        event.tool_use_id
                        and event.tool_input_json
                        and event.tool_use_id in pending_tool_uses
                    ):
                        pending_tool_uses[event.tool_use_id]["input_json_parts"].append(
                            event.tool_input_json
                        )

                case "tool_use_complete":
                    if event.tool_use_id and event.tool_use_id in pending_tool_uses:
                        info = pending_tool_uses[event.tool_use_id]
                        full_json = event.tool_input_json or "".join(info["input_json_parts"])
                        try:
                            tool_input = json.loads(full_json) if full_json else {}
                        except json.JSONDecodeError:
                            tool_input = {}
                        current_content.append(
                            ToolUseBlock(
                                id=event.tool_use_id,
                                name=info["name"],
                                input=tool_input,
                            )
                        )

                case "message_complete":
                    if event.usage:
                        usage = Usage(
                            input_tokens=event.usage.get("input_tokens", 0),
                            output_tokens=event.usage.get("output_tokens", 0),
                            cache_creation_input_tokens=event.usage.get(
                                "cache_creation_input_tokens", 0
                            ),
                            cache_read_input_tokens=event.usage.get("cache_read_input_tokens", 0),
                        )
                        state.total_input_tokens += usage.input_tokens
                        state.total_output_tokens += usage.output_tokens

                        # Record to cost tracker
                        from grimoire.services.cost_tracker import get_cost_tracker

                        get_cost_tracker().record(
                            model=params.provider.model,
                            input_tokens=usage.input_tokens,
                            output_tokens=usage.output_tokens,
                            cache_read_tokens=usage.cache_read_input_tokens,
                            cache_creation_tokens=usage.cache_creation_input_tokens,
                        )

        # Flush remaining text
        if current_text_parts:
            current_content.append(TextBlock(text="".join(current_text_parts)))

        # Create the assistant message
        assistant_msg = AssistantMessage(content=current_content, usage=usage)
        state.messages.append(assistant_msg)

        # Check for tool uses
        tool_uses = extract_tool_uses(assistant_msg)
        if not tool_uses:
            # No tool calls — the assistant is done
            yield QueryEvent(type="done", message=assistant_msg, all_messages=state.messages)
            return

        # Execute tools
        # Partition: read-only + concurrency-safe run in parallel, others run serially
        read_only_tools = []
        write_tools = []
        for tool_use in tool_uses:
            tool = params.tools.get(tool_use.name)
            if tool and tool.is_read_only and tool.is_concurrency_safe:
                read_only_tools.append(tool_use)
            else:
                write_tools.append(tool_use)

        # Run read-only tools concurrently
        if read_only_tools:
            results = await asyncio.gather(
                *[_execute_tool(tu, params, state) for tu in read_only_tools],
                return_exceptions=True,
            )
            for tool_use, result in zip(read_only_tools, results, strict=False):
                if isinstance(result, Exception):
                    result = ToolResult(content=f"Error: {result}", is_error=True)
                yield QueryEvent(
                    type="tool_result",
                    tool_name=tool_use.name,
                    tool_input=tool_use.input,
                    tool_result=result,
                    tool_use_id=tool_use.id,
                )
                state.messages.append(
                    create_tool_result_message(tool_use.id, result.content, result.is_error)
                )
                _inject_skill_content(result, state)

        # Run write tools serially
        for tool_use in write_tools:
            result = await _execute_tool(tool_use, params, state)
            yield QueryEvent(
                type="tool_result",
                tool_name=tool_use.name,
                tool_input=tool_use.input,
                tool_result=result,
                tool_use_id=tool_use.id,
            )
            state.messages.append(
                create_tool_result_message(tool_use.id, result.content, result.is_error)
            )
            _inject_skill_content(result, state)

        notifications = drain_notifications()
        if notifications:
            batched = "\n\n".join(
                f"<agent-notification>\n{n}\n</agent-notification>"
                for n in notifications
            )
            state.messages.append(create_user_message(batched))

        if should_auto_compact(state.messages):
            yield QueryEvent(
                type="stream",
                stream_event=StreamEvent(
                    type="text_delta", text="\n[Auto-compacting conversation...]\n"
                ),
            )

        yield QueryEvent(type="turn_complete")

    # Max turns reached
    yield QueryEvent(type="done", all_messages=state.messages)


async def _execute_tool(
    tool_use: ToolUseBlock,
    params: QueryParams,
    state: QueryState,
) -> ToolResult:
    """Execute a single tool use."""
    tool = params.tools.get(tool_use.name)
    if not tool:
        return ToolResult(
            content=f"Error: Unknown tool '{tool_use.name}'",
            is_error=True,
        )

    try:
        # Validate input against the tool's schema
        validated_input = tool.input_schema.model_validate(tool_use.input)

        # Check permissions (tool-level + mode-level)
        perm = await tool.check_permissions(validated_input, params.context)
        if not perm.allowed:
            return ToolResult(
                content=f"Permission denied: {perm.reason or 'Tool use was rejected'}",
                is_error=True,
            )

        # Check permission mode (default/plan/auto)
        from grimoire.core.permission import PermissionMode, check_tool_permission

        mode = params.context.permission_mode or PermissionMode.DEFAULT
        mode_perm = await check_tool_permission(
            tool,
            validated_input,
            params.context,
            mode=mode,
            warning=perm.warning,
        )
        if not mode_perm.allowed:
            return ToolResult(
                content=f"Blocked ({params.context.permission_mode.value} mode): {mode_perm.reason or 'Operation not allowed'}",
                is_error=True,
            )

        # Execute
        return await tool.call(validated_input, params.context)

    except Exception as e:
        return ToolResult(content=f"Error executing {tool_use.name}: {e}", is_error=True)


def _inject_skill_content(result: ToolResult, state: QueryState) -> None:
    """If a tool result carries skill injection metadata, append the skill
    content as a user message so the LLM sees it on the next turn."""
    if not result.metadata or "skill_inject" not in result.metadata:
        return
    skill_content = result.metadata["skill_inject"]
    skill_name = result.metadata.get("skill_name", "unknown")
    tagged = (
        f"<skill-name>{skill_name}</skill-name>\n"
        f"<skill-content>\n{skill_content}\n</skill-content>"
    )
    state.messages.append(create_user_message(tagged))
