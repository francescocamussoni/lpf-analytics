"""Human-readable club and season labels (no plotting)."""

from __future__ import annotations

import re

_YEAR_TOKEN = re.compile(r"^(19|20)\d{2}$")
_SMALL_WORDS = frozenset({"y", "de", "del", "la", "el", "los", "las", "en"})


def year_from_torneo(torneo: str | None) -> int | None:
    """Return the trailing four-digit year in a season slug, if any."""
    if not torneo:
        return None
    tokens = torneo.strip().split("-")
    if tokens and _YEAR_TOKEN.match(tokens[-1]):
        return int(tokens[-1])
    return None


def display_name_from_slug(slug: str) -> str:
    """Fallback club label when squad files have no display name."""
    parts = [part for part in slug.replace("_", "-").split("-") if part]
    if not parts:
        return slug
    words: list[str] = []
    for index, token in enumerate(parts):
        lower = token.lower()
        if index > 0 and lower in _SMALL_WORDS:
            words.append(lower)
        elif len(lower) <= 3 and lower.isalpha():
            words.append(lower.upper())
        else:
            words.append(lower.capitalize())
    return " ".join(words)
