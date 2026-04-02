"""Tests for cost tracking."""

from grimoire.services.cost_tracker import CostTracker


def test_record_usage():
    t = CostTracker()
    t.record("claude-sonnet-4-6", input_tokens=1000, output_tokens=500)
    assert t.total_input_tokens == 1000
    assert t.total_output_tokens == 500


def test_total_cost_calculation():
    t = CostTracker()
    # Sonnet: $3/M input, $15/M output
    t.record("claude-sonnet-4-6", input_tokens=1_000_000, output_tokens=1_000_000)
    assert abs(t.total_cost_usd - 18.0) < 0.01  # $3 + $15


def test_multiple_models():
    t = CostTracker()
    t.record("claude-sonnet-4-6", input_tokens=100, output_tokens=50)
    t.record("claude-haiku-4-5-20251001", input_tokens=200, output_tokens=100)
    assert t.total_input_tokens == 300
    assert t.total_output_tokens == 150
    assert len(t.model_usage) == 2


def test_format_summary():
    t = CostTracker()
    t.record("claude-sonnet-4-6", input_tokens=10000, output_tokens=5000)
    summary = t.format_summary()
    assert "Total cost:" in summary
    assert "Total tokens:" in summary


def test_cache_tokens():
    t = CostTracker()
    t.record(
        "claude-sonnet-4-6",
        input_tokens=1000,
        output_tokens=500,
        cache_read_tokens=2000,
        cache_creation_tokens=500,
    )
    usage = t.model_usage["claude-sonnet-4-6"]
    assert usage.cache_read_tokens == 2000
    assert usage.cache_creation_tokens == 500
