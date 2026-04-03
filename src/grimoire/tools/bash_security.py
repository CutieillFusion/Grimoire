"""Bash command security checks — detect potentially dangerous patterns.

Identifies shell injection vectors and dangerous constructs in commands.
When a command fails these checks, the permission system should prompt
the user rather than auto-allowing.
"""

from __future__ import annotations

import re

# Patterns that indicate potentially dangerous shell constructs.
# Each is (compiled regex, human-readable description).
DANGEROUS_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\$\("), "$() command substitution"),
    (re.compile(r"\$\{"), "${} parameter substitution"),
    (re.compile(r"<\("), "process substitution <()"),
    (re.compile(r">\("), "process substitution >()"),
    (re.compile(r"\$\["), "$[] legacy arithmetic expansion"),
]

# Backticks need special handling — must be unescaped
_BACKTICK_RE = re.compile(r"(?<!\\)`")


def _check_backticks(command: str) -> str | None:
    """Check for unescaped backtick command substitution."""
    if _BACKTICK_RE.search(command):
        return "backtick command substitution"
    return None


def _check_dangerous_patterns(command: str) -> str | None:
    """Check for known dangerous shell patterns outside quoted strings.

    This is a simplified check that scans the full command. It does NOT
    attempt full shell parsing — a command substitution inside single
    quotes is actually safe in bash, but we flag it conservatively.
    The user can always approve at the permission prompt.
    """
    for pattern, description in DANGEROUS_PATTERNS:
        if pattern.search(command):
            return description
    return _check_backticks(command)


def _check_newline_injection(command: str) -> str | None:
    """Detect newlines that could hide commands from visual inspection."""
    # Newlines in double-quoted strings can be dangerous with variable expansion
    if "\n" in command:
        # Allow newlines in heredocs (<<) — those are expected
        if "<<" in command:
            return None
        return "command contains embedded newlines"
    return None


def is_command_safe(command: str) -> tuple[bool, str | None]:
    """Check if a bash command is free of known injection vectors.

    Returns (safe, reason) where:
    - safe=True, reason=None: no dangerous patterns detected
    - safe=False, reason=str: describes the detected pattern

    This check is conservative — it may flag safe commands. The permission
    system should prompt the user rather than blocking outright.
    """
    # Check for dangerous shell constructs
    reason = _check_dangerous_patterns(command)
    if reason:
        return False, reason

    # Check for newline injection
    reason = _check_newline_injection(command)
    if reason:
        return False, reason

    return True, None
