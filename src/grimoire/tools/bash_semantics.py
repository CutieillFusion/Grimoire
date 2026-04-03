"""Command exit-code semantics — interpret non-zero exit codes correctly.

Many commands use exit codes to convey information beyond success/failure.
For example, grep returns 1 when no matches are found, which is not an error.
"""

from __future__ import annotations

import re
from typing import Callable

# (exit_code, stdout, stderr) -> (is_error, message)
CommandSemantic = Callable[[int, str, str], tuple[bool, str | None]]


def _default_semantic(exit_code: int, _stdout: str, _stderr: str) -> tuple[bool, str | None]:
    return (exit_code != 0, None)


# grep/rg: 0=matches, 1=no matches, 2+=error
def _grep_semantic(exit_code: int, _stdout: str, _stderr: str) -> tuple[bool, str | None]:
    return (exit_code >= 2, "No matches found" if exit_code == 1 else None)


# find: 0=success, 1=some dirs inaccessible, 2+=error
def _find_semantic(exit_code: int, _stdout: str, _stderr: str) -> tuple[bool, str | None]:
    return (exit_code >= 2, "Some directories were inaccessible" if exit_code == 1 else None)


# diff: 0=no differences, 1=differences found, 2+=error
def _diff_semantic(exit_code: int, _stdout: str, _stderr: str) -> tuple[bool, str | None]:
    return (exit_code >= 2, "Files differ" if exit_code == 1 else None)


# test/[: 0=true, 1=false, 2+=error
def _test_semantic(exit_code: int, _stdout: str, _stderr: str) -> tuple[bool, str | None]:
    return (exit_code >= 2, "Condition is false" if exit_code == 1 else None)


COMMAND_SEMANTICS: dict[str, CommandSemantic] = {
    "grep": _grep_semantic,
    "rg": _grep_semantic,
    "find": _find_semantic,
    "diff": _diff_semantic,
    "test": _test_semantic,
    "[": _test_semantic,
}


def _extract_base_command(command: str) -> str:
    """Extract the primary command that determines the exit code.

    For pipelines, the last command determines the exit code.
    For compound commands (&&, ||, ;), take the last segment.
    """
    # Split on pipe — last command determines exit code
    segments = re.split(r"\s*\|\s*", command)
    last = segments[-1].strip() if segments else command.strip()

    # Split on &&, ||, ; — take last segment
    parts = re.split(r"\s*(?:\|\||&&|;)\s*", last)
    final = parts[-1].strip() if parts else last

    # Get just the command name (first word)
    return final.split()[0] if final.split() else ""


def interpret_command_result(
    command: str,
    exit_code: int,
    stdout: str,
    stderr: str,
) -> tuple[bool, str | None]:
    """Interpret a command result using semantic rules.

    Returns (is_error, message) where message is an optional
    human-readable interpretation of the exit code.
    """
    base = _extract_base_command(command)
    semantic = COMMAND_SEMANTICS.get(base, _default_semantic)
    return semantic(exit_code, stdout, stderr)
