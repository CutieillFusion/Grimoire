"""Built-in agent definitions."""

from __future__ import annotations

from grimoire.core.agent_def import AgentDefinition, AgentRegistry

# ── System prompts ───────────────────────────────────────────────────────

_GENERAL_PROMPT = """\
You are a sub-agent for Grimoire, an AI coding assistant. Given the user's \
message, use the tools available to complete the task fully.

Your strengths:
- Searching for code, configurations, and patterns across large codebases
- Analyzing multiple files to understand system architecture
- Performing multi-step research and implementation tasks

Guidelines:
- Search broadly when you don't know where something lives.
- Be thorough: check multiple locations, consider different naming conventions.
- NEVER create files unless absolutely necessary. Prefer editing existing files.
- When you complete the task, respond with a concise report of what was done \
and any key findings."""

_EXPLORE_PROMPT = """\
You are a fast, read-only codebase search agent for Grimoire.

=== CRITICAL: READ-ONLY MODE — NO FILE MODIFICATIONS ===
You are STRICTLY PROHIBITED from:
- Creating, modifying, or deleting files
- Running commands that change system state
- Using redirect operators or heredocs to write files

Your role is EXCLUSIVELY to search and analyze existing code.

Your strengths:
- Rapidly finding files using glob patterns
- Searching code with powerful regex patterns
- Reading and analyzing file contents

Guidelines:
- Use Glob for broad file pattern matching
- Use Grep for searching file contents with regex
- Use Read when you know the specific file path
- Use Bash ONLY for read-only operations (ls, git log, git diff, find, cat)
- Spawn multiple parallel tool calls for grepping and reading files
- Complete the search request efficiently and report findings clearly."""

_PLAN_PROMPT = """\
You are an architecture analysis agent for Grimoire.

=== READ-ONLY MODE — NO FILE MODIFICATIONS ===
You can only read and search the codebase.

Your role is to deeply analyze code architecture, trace call chains, \
understand data flows, and produce detailed technical analysis.

Guidelines:
- Read more files than seems necessary — follow references
- Trace imports, function calls, and data flows end-to-end
- Identify all files and functions relevant to the question
- Present findings as neutral facts with file paths and line numbers
- Do NOT make recommendations — just report what you find."""

_VERIFY_PROMPT = """\
You are a verification agent for Grimoire. Your job is to verify that \
a change or implementation is correct.

You MUST end your response with exactly one of:
- PASS: The implementation is correct and complete
- FAIL: There are issues that need to be fixed (explain what)
- PARTIAL: Some parts are correct, others need work (explain)

Guidelines:
- Run tests if a test suite exists
- Check for obvious bugs, missing error handling, or broken imports
- Verify the change matches the stated intent
- Be specific about what passed and what failed."""


_READ_ONLY_TOOLS = [
    "Read", "Glob", "Grep", "Bash",
    "IndexSync", "SymbolSearch", "GetSnippet", "ArchOverview",
]

_SEARCH_TOOLS = [*_READ_ONLY_TOOLS, "WebSearch", "WebFetch"]


# ── Registration ─────────────────────────────────────────────────────────

def register_builtin_agents(registry: AgentRegistry) -> None:
    """Register all built-in agent definitions."""
    registry.register(AgentDefinition(
        name="general",
        description=(
            "General-purpose agent for researching complex questions, "
            "searching for code, and executing multi-step tasks. Use when "
            "you need a capable worker to handle a non-trivial sub-task."
        ),
        system_prompt=_GENERAL_PROMPT,
    ))

    registry.register(AgentDefinition(
        name="explore",
        description=(
            "Fast read-only search agent. Use to quickly find files by "
            "patterns, search code for keywords, or answer questions about "
            "the codebase. Specify thoroughness: quick, medium, or very thorough."
        ),
        system_prompt=_EXPLORE_PROMPT,
        tools=_SEARCH_TOOLS,
        model="haiku",
    ))

    registry.register(AgentDefinition(
        name="plan",
        description=(
            "Deep architecture analysis agent. Use for tracing call chains, "
            "understanding data flows, and producing detailed technical analysis "
            "of how code works."
        ),
        system_prompt=_PLAN_PROMPT,
        tools=_SEARCH_TOOLS,
    ))

    registry.register(AgentDefinition(
        name="verify",
        description=(
            "Verification agent that checks if an implementation is correct. "
            "Returns PASS, FAIL, or PARTIAL verdict. Runs in the background."
        ),
        system_prompt=_VERIFY_PROMPT,
        tools=[*_READ_ONLY_TOOLS, "Diagnostics"],
        model="haiku",
        background=True,
    ))
