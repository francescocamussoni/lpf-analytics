"""Player Stats season helpers and support-capture errors.

Discovers the public Scoresway ``/player-stats`` URL for an allowlisted Liga
Profesional edition without hardcoding a tournament id. Season years come from
the Season dropdown (four-digit labels) or from ``--torneo``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from lpf.scraping.discover.browser import SCORESWAY_BASE
from lpf.scraping.discover.competitions import (
    competition_allowed,
    parse_competition_url,
    slug_to_label,
)
from lpf.scraping.settings import CompetitionRules

_YEAR_IN_TEXT = re.compile(r"(19\d{2}|20\d{2})")
_YEAR_ONLY = re.compile(r"^(19\d{2}|20\d{2})$")
_SEASON_LABEL = re.compile(r"^(19\d{2}|20\d{2})$")

# Broader than discover.competitions.COMPETITION_PATH_RE: includes player-stats.
_COMPETITION_TAB_RE = re.compile(
    r"/en_GB/soccer/(?P<slug>[^/]+)/(?P<tournament_id>[a-z0-9]+)"
    r"(?:/(?P<tab>fixtures|results|teams|player-stats|tables))?(?:/|$)"
)


class SupportCaptureError(Exception):
    """Base error for Player Stats support ingest (squads / crests)."""


class SquadsCaptureError(SupportCaptureError):
    """Failed to capture the ``soccerdata/squads`` feed."""


class CrestsCaptureError(SupportCaptureError):
    """Failed to capture club crest images from Player Stats HTML."""


class BirthdaysCaptureError(SupportCaptureError):
    """Failed to capture club ``dateOfBirth`` feeds from Teams."""


@dataclass(frozen=True)
class SeasonOption:
    """One Season dropdown entry on Player Stats."""

    year: int
    label: str
    value: str


def parse_torneo_year(torneo: str | None) -> int | None:
    """Return the calendar year implied by ``--torneo``.

    ``None`` means no filter (all Season dropdown years). A bare year
    (``"2026"``) or a slug containing a 1900–2099 token
    (``liga-profesional-argentina-2026``) yields that year. The last
    matching token wins when several appear.

    Raises
    ------
    ValueError
        If *torneo* is a non-empty string with no parseable year (CLI exit 2).
    """
    if torneo is None:
        return None
    text = torneo.strip()
    if not text:
        raise ValueError("torneo must include a four-digit year")
    if _YEAR_ONLY.match(text):
        return int(text)
    matches = [int(token) for token in _YEAR_IN_TEXT.findall(text)]
    if not matches:
        raise ValueError("torneo must include a four-digit year")
    return matches[-1]


def season_options_from_select(raw_options: list[dict[str, Any]]) -> list[SeasonOption]:
    """Parse ``<select>`` option dicts (``text`` / ``value``) into Season rows."""
    options: list[SeasonOption] = []
    seen: set[int] = set()
    for item in raw_options:
        label = str(item.get("text") or item.get("label") or "").strip()
        if not _SEASON_LABEL.match(label):
            continue
        year = int(label)
        if year in seen:
            continue
        seen.add(year)
        options.append(
            SeasonOption(year=year, label=label, value=str(item.get("value") or label))
        )
    return options


def filter_season_options(
    options: list[SeasonOption],
    year: int | None,
) -> list[SeasonOption]:
    """Keep all options, or only those matching *year*."""
    if year is None:
        return list(options)
    return [option for option in options if option.year == year]


def build_player_stats_url(slug: str, tournament_id: str) -> str:
    """Public Player Stats URL for a competition edition."""
    return f"{SCORESWAY_BASE}/soccer/{slug}/{tournament_id}/player-stats"


def build_teams_url(slug: str, tournament_id: str) -> str:
    """Public Teams tab URL (club list + crests for the edition)."""
    return f"{SCORESWAY_BASE}/soccer/{slug}/{tournament_id}/teams"


def teams_url_from_player_stats_url(url: str) -> str:
    """Rewrite a Player Stats (or other competition tab) URL to ``/teams``."""
    parsed = parse_competition_tab_url(url)
    if not parsed:
        return url.replace("/player-stats", "/teams")
    slug, tournament_id = parsed
    return build_teams_url(slug, tournament_id)


def parse_competition_tab_url(url: str) -> tuple[str, str] | None:
    """Return ``(slug, tournament_id)`` from a Scoresway competition URL."""
    parsed = parse_competition_url(url)
    if parsed:
        return parsed
    path = urlparse(url).path
    match = _COMPETITION_TAB_RE.search(path)
    if not match:
        return None
    return match.group("slug"), match.group("tournament_id")


def player_stats_url_from_competition_url(url: str) -> str | None:
    """Rewrite a fixtures/results/teams/player-stats URL to ``/player-stats``."""
    parsed = parse_competition_tab_url(url)
    if not parsed:
        return None
    slug, tournament_id = parsed
    return build_player_stats_url(slug, tournament_id)


def teams_season_url(option: SeasonOption) -> str | None:
    """Absolute Teams-tab URL for a Season dropdown option, if resolvable."""
    stats = season_page_url(option)
    if not stats:
        return None
    return teams_url_from_player_stats_url(stats)


def season_page_url(option: SeasonOption) -> str | None:
    """Absolute Player Stats URL for a Season dropdown option, if the value is a path."""
    value = (option.value or "").strip()
    if not value or value == option.label:
        return None
    if value.startswith("http://") or value.startswith("https://"):
        return player_stats_url_from_competition_url(value)
    path = value if value.startswith("/") else f"/{value}"
    origin = "https://www.scoresway.com"
    return player_stats_url_from_competition_url(origin + path)


# Competition <select> is first on Player Stats; Season is typically hidden native.
SEASON_SELECT_CSS = 'select[aria-labelledby*="season" i]'


def player_stats_url_from_links(
    hrefs: list[str],
    rules: CompetitionRules,
) -> str | None:
    """First allowlisted competition link, rewritten to Player Stats.

    Does not hardcode a tournament id; the id comes from the discovered href.
    """
    for href in hrefs:
        parsed = parse_competition_tab_url(href)
        if not parsed:
            continue
        slug, tournament_id = parsed
        display = slug_to_label(slug)
        if not competition_allowed(slug=slug, display_name=display, rules=rules):
            continue
        return build_player_stats_url(slug, tournament_id)
    return None
