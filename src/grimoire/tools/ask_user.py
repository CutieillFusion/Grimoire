"""AskUser tool — let the LLM ask the user clarifying questions."""

from __future__ import annotations

from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolUseContext


class AskUserOption(BaseModel):
    label: str = Field(description="Short display text for this choice (1-5 words)")
    description: str = Field(description="Explanation of what this option means")


class AskUserInput(BaseModel):
    question: str = Field(description="The question to ask the user")
    options: list[AskUserOption] = Field(
        description="2-4 choices for the user to select from. An 'Other' free-text option is added automatically.",
        min_length=2,
        max_length=4,
    )


class AskUserTool(Tool):
    name = "AskUser"
    description = (
        "Ask the user a question with multiple-choice options. "
        "Use this when you need clarification, a decision, or user input before proceeding. "
        "The user will see the options plus an automatic 'Other' option for free-text input."
    )
    input_schema = AskUserInput
    is_read_only = True
    is_concurrency_safe = False

    async def call(self, tool_input: AskUserInput, context: ToolUseContext) -> ToolResult:
        if not context.ask_user_callback:
            return ToolResult(
                content="No ask-user handler available (non-interactive mode).",
                is_error=True,
            )

        options = [
            {"label": opt.label, "description": opt.description} for opt in tool_input.options
        ]
        answer = await context.ask_user_callback(tool_input.question, options)
        return ToolResult(content=answer)
