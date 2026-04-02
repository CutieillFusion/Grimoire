"""Plan file management — store and retrieve plans as markdown files."""

from __future__ import annotations

import random
from pathlib import Path

from grimoire.constants.identity import CONFIG_DIR_NAME

# Word lists for slug generation
_ADJECTIVES = [
    "ancient",
    "blazing",
    "cosmic",
    "dark",
    "ethereal",
    "frozen",
    "gilded",
    "hidden",
    "iron",
    "jade",
    "keen",
    "lunar",
    "mystic",
    "noble",
    "obsidian",
    "phantom",
    "quiet",
    "runic",
    "shadow",
    "twilight",
    "unseen",
    "void",
    "wicked",
    "xenial",
    "yearning",
    "zealous",
    "amber",
    "crimson",
    "emerald",
    "golden",
    "hollow",
    "ivory",
    "molten",
    "onyx",
    "primal",
    "scarlet",
    "silver",
    "spectral",
    "stormy",
    "thorned",
    "veiled",
    "woven",
]

_VERBS = [
    "binding",
    "brewing",
    "casting",
    "dreaming",
    "etching",
    "forging",
    "glowing",
    "haunting",
    "invoking",
    "joining",
    "kindling",
    "lurking",
    "melting",
    "naming",
    "opening",
    "piercing",
    "questing",
    "rising",
    "seeking",
    "turning",
    "unveiling",
    "vanishing",
    "weaving",
    "yielding",
    "blazing",
    "crafting",
    "drifting",
    "echoing",
    "flowing",
    "guarding",
]

_NOUNS = [
    "abyss",
    "blade",
    "crown",
    "dragon",
    "ember",
    "flame",
    "grimoire",
    "hex",
    "idol",
    "jewel",
    "key",
    "labyrinth",
    "mirror",
    "nexus",
    "oracle",
    "phantom",
    "quartz",
    "relic",
    "scepter",
    "throne",
    "urn",
    "vault",
    "ward",
    "phoenix",
    "serpent",
    "sigil",
    "specter",
    "talisman",
    "tome",
    "wraith",
    "altar",
    "chalice",
    "dagger",
]

# Cache: session_id -> slug
_slug_cache: dict[str, str] = {}


def generate_slug() -> str:
    """Generate a random adjective-verb-noun slug."""
    return f"{random.choice(_ADJECTIVES)}-{random.choice(_VERBS)}-{random.choice(_NOUNS)}"


def get_plans_dir() -> Path:
    """Get the plans directory, creating it if needed."""
    plans_dir = Path.home() / CONFIG_DIR_NAME / "plans"
    plans_dir.mkdir(parents=True, exist_ok=True)
    return plans_dir


def get_plan_slug(session_id: str) -> str:
    """Get or generate a plan slug for this session."""
    if session_id in _slug_cache:
        return _slug_cache[session_id]

    plans_dir = get_plans_dir()

    # Generate a unique slug (retry if file exists)
    for _ in range(10):
        slug = generate_slug()
        if not (plans_dir / f"{slug}.md").exists():
            _slug_cache[session_id] = slug
            return slug

    # Fallback — just use it even if it exists
    _slug_cache[session_id] = slug
    return slug


def get_plan_file_path(session_id: str) -> str:
    """Get the plan file path for this session."""
    slug = get_plan_slug(session_id)
    return str(get_plans_dir() / f"{slug}.md")


def get_plan(session_id: str) -> str | None:
    """Read the plan from disk. Returns None if no plan file exists."""
    path = Path(get_plan_file_path(session_id))
    if path.exists():
        return path.read_text().strip()
    return None


def is_plan_file(path: str, session_id: str) -> bool:
    """Check if a path is the current session's plan file."""
    if session_id not in _slug_cache:
        return False
    plan_path = get_plan_file_path(session_id)
    # Normalize both paths for comparison
    try:
        return str(Path(path).resolve()) == str(Path(plan_path).resolve())
    except (OSError, ValueError):
        return False


def clear_plan_cache(session_id: str | None = None) -> None:
    """Clear the plan slug cache."""
    if session_id:
        _slug_cache.pop(session_id, None)
    else:
        _slug_cache.clear()
