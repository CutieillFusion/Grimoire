"""Cost tracking — accumulate token usage and estimate USD cost."""

from __future__ import annotations

from dataclasses import dataclass, field

# Pricing per million tokens (USD) — approximate as of 2026
MODEL_PRICING: dict[str, tuple[float, float]] = {
    # (input $/M, output $/M)
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-opus-4-6": (15.0, 75.0),
    "claude-haiku-4-5-20251001": (0.80, 4.0),
    # Fallback
    "default": (3.0, 15.0),
}


@dataclass
class ModelUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class CostTracker:
    """Tracks token usage and estimated cost across a session."""

    model_usage: dict[str, ModelUsage] = field(default_factory=dict)

    def record(
        self,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_read_tokens: int = 0,
        cache_creation_tokens: int = 0,
    ) -> None:
        """Record token usage for a model."""
        if model not in self.model_usage:
            self.model_usage[model] = ModelUsage()

        usage = self.model_usage[model]
        usage.input_tokens += input_tokens
        usage.output_tokens += output_tokens
        usage.cache_read_tokens += cache_read_tokens
        usage.cache_creation_tokens += cache_creation_tokens

        # Calculate cost
        pricing = MODEL_PRICING.get(model, MODEL_PRICING["default"])
        input_cost = (input_tokens / 1_000_000) * pricing[0]
        output_cost = (output_tokens / 1_000_000) * pricing[1]
        # Cache reads are 90% cheaper, cache creation is 25% more expensive
        cache_read_cost = (cache_read_tokens / 1_000_000) * pricing[0] * 0.1
        cache_create_cost = (cache_creation_tokens / 1_000_000) * pricing[0] * 1.25
        usage.cost_usd += input_cost + output_cost + cache_read_cost + cache_create_cost

    @property
    def total_input_tokens(self) -> int:
        return sum(u.input_tokens for u in self.model_usage.values())

    @property
    def total_output_tokens(self) -> int:
        return sum(u.output_tokens for u in self.model_usage.values())

    @property
    def total_cost_usd(self) -> float:
        return sum(u.cost_usd for u in self.model_usage.values())

    def format_summary(self) -> str:
        """Format a human-readable cost summary."""
        lines = [f"Total cost: ${self.total_cost_usd:.4f}"]
        lines.append(
            f"Total tokens: {self.total_input_tokens:,} in / {self.total_output_tokens:,} out"
        )

        if len(self.model_usage) > 1:
            lines.append("")
            for model, usage in sorted(self.model_usage.items()):
                lines.append(
                    f"  {model}: ${usage.cost_usd:.4f} "
                    f"({usage.input_tokens:,} in / {usage.output_tokens:,} out)"
                )

        return "\n".join(lines)


# Global singleton
_tracker: CostTracker | None = None


def get_cost_tracker() -> CostTracker:
    global _tracker
    if _tracker is None:
        _tracker = CostTracker()
    return _tracker
