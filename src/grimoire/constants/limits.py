"""Token limits, timeouts, and other constants."""

# Default model — no date suffix for latest models
DEFAULT_MODEL = "claude-sonnet-4-6"

# Context window sizes
DEFAULT_CONTEXT_WINDOW = 200_000
EXTENDED_CONTEXT_WINDOW = 1_000_000

# Auto-compact thresholds
AUTOCOMPACT_BUFFER_TOKENS = 13_000
COMPACT_SUMMARY_RESERVED_TOKENS = 20_000

# Token estimation
CHARS_PER_TOKEN = 4

# Bash tool
DEFAULT_BASH_TIMEOUT_MS = 120_000
MAX_BASH_TIMEOUT_MS = 600_000

# Max output tokens
DEFAULT_MAX_OUTPUT_TOKENS = 16_384
CAPPED_MAX_OUTPUT_TOKENS = 128_000

# Tool result limits
MAX_TOOL_RESULT_CHARS = 100_000
