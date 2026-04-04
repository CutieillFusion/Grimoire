"""Agent definition data model and registry."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentDefinition:
    """Defines a sub-agent that the main agent can spawn.

    Each definition specifies a system prompt, tool set, model override,
    and execution behavior. The LLM sees the agent's ``name`` and
    ``description`` when deciding which agent to invoke.
    """

    name: str
    description: str
    system_prompt: str
    tools: list[str] | None = None  # None or ["*"] = all; explicit list = allowlist
    disallowed_tools: list[str] | None = None
    model: str | None = None  # None = inherit parent model
    permission_mode: str | None = None
    max_turns: int = 50
    background: bool = False
    source: str = "built-in"


class AgentRegistry:
    """Registry of available agent definitions, analogous to ToolRegistry."""

    def __init__(self) -> None:
        self._agents: dict[str, AgentDefinition] = {}

    def register(self, agent: AgentDefinition) -> None:
        self._agents[agent.name] = agent

    def get(self, name: str) -> AgentDefinition | None:
        return self._agents.get(name)

    def all(self) -> list[AgentDefinition]:
        return list(self._agents.values())

    def available_descriptions(self) -> str:
        """Format agent descriptions for the Agent tool prompt."""
        if not self._agents:
            return "No agents available."
        lines = []
        for agent in self._agents.values():
            bg = " (always runs in background)" if agent.background else ""
            model = f", model: {agent.model}" if agent.model else ""
            lines.append(f"- {agent.name}: {agent.description}{model}{bg}")
        return "\n".join(lines)

    def __len__(self) -> int:
        return len(self._agents)

    def __contains__(self, name: str) -> bool:
        return name in self._agents
