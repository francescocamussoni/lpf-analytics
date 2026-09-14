"""Human-readable labels for pitch figures (competition, date, club names)."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from lpf.analytics.config import get_data_root_path
from lpf.core.paths import crests_dir

_YEAR_TOKEN = re.compile(r"^(19|20)\d{2}$")
_SMALL_WORDS = frozenset({"y", "de", "del", "la", "el", "los", "las", "en"})
_MONTHS_ES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
_CREST_EXTS = ("png", "jpg", "jpeg", "webp")


def format_torneo_label(torneo: str) -> str:
    """Turn ``liga-profesional-argentina-2025`` into a readable competition name."""
    tokens = [part for part in torneo.strip().split("-") if part]
    if not tokens:
        return torneo
    year = ""
    if _YEAR_TOKEN.match(tokens[-1]):
        year = tokens.pop()
    words: list[str] = []
    for index, token in enumerate(tokens):
        lower = token.lower()
        if index > 0 and lower in _SMALL_WORDS:
            words.append(lower)
        else:
            words.append(lower.capitalize())
    heading = " ".join(words) if words else torneo
    if year:
        return f"{heading} {year}".strip()
    return heading


def format_match_date(value: str) -> str:
    """Format ``YYYY-MM-DD`` as a short Spanish date (``8 feb 2025``)."""
    try:
        parsed = date.fromisoformat(value[:10])
    except ValueError:
        return value
    return f"{parsed.day} {_MONTHS_ES[parsed.month - 1]} {parsed.year}"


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


def crest_path_for_slug(slug: str, data_root: Path | None = None) -> Path | None:
    """Return ``crests/{slug}.{ext}`` when the file exists; never imports scraping.

    Event folders use short slugs (``rosario-central``); scraped files often
    include a prefix from the official name (``ca-rosario-central.png``).
    """
    root = data_root if data_root is not None else get_data_root_path()
    folder = crests_dir(root)
    if not folder.is_dir() or not slug:
        return None
    exact: list[Path] = []
    suffixed: list[Path] = []
    suffix = f"-{slug}"
    for path in folder.iterdir():
        if not path.is_file() or path.suffix.lstrip(".").lower() not in _CREST_EXTS:
            continue
        stem = path.stem
        if stem == slug:
            exact.append(path)
        elif stem.endswith(suffix):
            suffixed.append(path)
    if exact:
        return sorted(exact)[0]
    if suffixed:
        return min(suffixed, key=lambda path: len(path.stem))
    return None


def build_scope_subtitle(
    *,
    torneo: str | None,
    kickoff_date: str | None = None,
) -> str:
    """Competition (+ match date). Never includes a match id."""
    competition = format_torneo_label(torneo) if torneo else "Todos los torneos"
    if kickoff_date:
        return f"{competition} · {format_match_date(kickoff_date)}"
    return competition
