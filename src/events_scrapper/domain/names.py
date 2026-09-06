"""Club and competition name helpers."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

LabelFamily = Literal[
    "liga_profesional",
    "superliga",
    "primera_a",
    "primera_division",
    "other_top_flight",
]

ROSARIO_CENTRAL_ALIASES: frozenset[str] = frozenset(
    {
        "rosario central",
        "club atletico rosario central",
        "club atlético rosario central",
        "ca rosario central",
        "central",
    }
)

_LABEL_FAMILY_PATTERNS: list[tuple[str, LabelFamily]] = [
    ("liga profesional", "liga_profesional"),
    ("superliga", "superliga"),
    ("primera a", "primera_a"),
    ("primera división", "primera_division"),
    ("primera division", "primera_division"),
    ("torneo inicial", "primera_a"),
    ("torneo final", "primera_a"),
    ("apertura", "liga_profesional"),
    ("clausura", "liga_profesional"),
]


def normalize_name(value: str) -> str:
    """Lowercase, strip accents, collapse whitespace."""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    return re.sub(r"\s+", " ", text)


def is_rosario_central(team_name: str) -> bool:
    return normalize_name(team_name) in ROSARIO_CENTRAL_ALIASES


def venue_role_for_central(home_team: str, away_team: str) -> Literal["home", "away"] | None:
    if is_rosario_central(home_team):
        return "home"
    if is_rosario_central(away_team):
        return "away"
    return None


def opponent_for_central(home_team: str, away_team: str) -> str | None:
    role = venue_role_for_central(home_team, away_team)
    if role == "home":
        return away_team
    if role == "away":
        return home_team
    return None


def classify_label_family(competition_name: str) -> LabelFamily:
    """Map a Scoresway competition label to a canonical family."""
    name = normalize_name(competition_name)
    for pattern, family in _LABEL_FAMILY_PATTERNS:
        if pattern in name:
            return family
    return "other_top_flight"


def is_denied_competition(
    competition_name: str,
    deny_patterns: list[str],
) -> bool:
    name = normalize_name(competition_name)
    return any(pattern in name for pattern in deny_patterns)


def is_allowed_competition(
    competition_name: str,
    allow_patterns: list[str],
    deny_patterns: list[str],
) -> bool:
    if is_denied_competition(competition_name, deny_patterns):
        return False
    name = normalize_name(competition_name)
    return any(pattern in name for pattern in allow_patterns)


def slugify_season(display_name: str) -> str:
    """Filesystem-safe folder name for a tournament edition."""
    text = normalize_name(display_name)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "temporada"


def slugify_team(team_name: str) -> str:
    """Filesystem-safe readable slug from a club name (FR-006)."""
    text = normalize_name(team_name)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "equipo"


def disambiguate_team_slug(base_slug: str, source_contestant_id: str) -> str:
    """Append stable source id suffix when two clubs collide on base slug."""
    safe = re.sub(r"[^a-z0-9-]+", "", source_contestant_id.lower()).strip("-")
    suffix = safe or source_contestant_id.lower()
    return f"{base_slug}-{suffix}"


class TeamSlugRegistry:
    """Assign stable slugs; disambiguate collisions within a discovery scope."""

    def __init__(self) -> None:
        self._slug_owner: dict[str, str] = {}
        self._disambiguated: set[str] = set()

    def slug_for(self, team_name: str, source_contestant_id: str | None = None) -> str:
        base = slugify_team(team_name)
        if not source_contestant_id:
            return base

        owner = self._slug_owner.get(base)
        if owner is None:
            self._slug_owner[base] = source_contestant_id
            return base
        if owner == source_contestant_id:
            return base

        disambiguated = disambiguate_team_slug(base, source_contestant_id)
        self._disambiguated.add(disambiguated)
        self._slug_owner[disambiguated] = source_contestant_id
        return disambiguated

    @property
    def disambiguated_slugs(self) -> frozenset[str]:
        return frozenset(self._disambiguated)
