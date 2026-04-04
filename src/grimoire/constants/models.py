"""Model aliases, API IDs, and display names."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ModelInfo:
    api_id: str
    display_name: str
    aliases: list[str] = field(default_factory=list)


MODELS = [
    ModelInfo("claude-opus-4-6", "Opus 4.6", ["opus"]),
    ModelInfo("claude-opus-4-6[1m]", "Opus 4.6 (1M)", ["opus[1m]"]),
    ModelInfo("claude-sonnet-4-6", "Sonnet 4.6", ["sonnet"]),
    ModelInfo("claude-sonnet-4-6[1m]", "Sonnet 4.6 (1M)", ["sonnet[1m]"]),
    ModelInfo("claude-haiku-4-5-20251001", "Haiku 4.5", ["haiku"]),
]


def resolve_model(name: str) -> str:
    """Resolve an alias, display name, or ID to an API ID. Returns input unchanged if not recognized."""
    lower = name.lower()
    for m in MODELS:
        if lower == m.api_id or lower in m.aliases or lower == m.display_name.lower():
            return m.api_id
    return name


def display_name(api_id: str) -> str:
    """Get human-readable display name for an API ID. Falls back to the raw ID."""
    for m in MODELS:
        if api_id == m.api_id:
            return m.display_name
    return api_id


def known_models() -> list[ModelInfo]:
    """Return all known models."""
    return list(MODELS)
