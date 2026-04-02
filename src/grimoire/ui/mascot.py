"""Grimoire mascot — the cat from Claude Code's LogoV2."""

from __future__ import annotations

# The cat from src/components/LogoV2/Cat.tsx
# Colors: cat_body, cat_eyes, cat_whiskers
CAT_LINES = [
    "   ╱|、",
    " (˚ˎ 。7",
    "  |、˜〵",
    "  じしˍ,)ノ",
]


def render_cat() -> list[str]:
    """Return the cat ASCII art lines."""
    return list(CAT_LINES)


def render_cat_colored() -> list[str]:
    """Return the cat with Rich markup colors."""
    return [
        "[rgb(180,130,255)]   ╱|、[/]",
        "[rgb(180,130,255)] ([/][white]˚[/][white]ˎ [/][white]。[/][rgb(180,130,255)]7[/]",
        "[rgb(180,130,255)]  |[/][white]、˜[/][rgb(180,130,255)]〵[/]",
        "[rgb(180,130,255)]  じしˍ,)ノ[/]",
    ]
