"""Competition allow/deny filtering and tournament enumeration."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlparse

from playwright.sync_api import Page

from lpf.scraping.discover.browser import (
    COMPETITIONS_URL,
    SCORESWAY_BASE,
    collect_soccer_links,
    discovery_session,
    goto_and_wait,
)
from lpf.scraping.domain.names import (
    LabelFamily,
    classify_label_family,
    is_allowed_competition,
    is_denied_competition,
)
from lpf.scraping.settings import CompetitionRules

COMPETITION_PATH_RE = re.compile(
    r"/en_GB/soccer/(?P<slug>[^/]+)/(?P<tournament_id>[a-z0-9]+)/(?:fixtures|results|teams)(?:/|$)"
)

SEASON_OPTION_RE = re.compile(r"^\d{4}$")

# Extra deny substrings for youth / regional / foreign leagues with similar labels.
EXTRA_DENY_SLUG_PATTERNS: tuple[str, ...] = (
    "femenina",
    "women",
    "u19",
    "u21",
    "juvenil",
    "federal",
    "rfef",
    "metropolitana",
    "primera-b",
    "primera-c",
    "primera-d",
    "primera-nacional",
    "copa-",
    "copa_",
    "premier",
    "divisional",
    "federacion",
    "federación",
)

ARGENTINA_SLUG_MARKERS: tuple[str, ...] = (
    "argentina",
    "liga-profesional-argentina",
)


@dataclass(frozen=True)
class TournamentCandidate:
    slug: str
    source_tournament_id: str
    display_name: str
    label_family: LabelFamily
    source_url: str


def slug_to_label(slug: str) -> str:
    return unquote(slug).replace("-", " ")


def is_extra_denied_slug(slug: str) -> bool:
    lowered = slug.lower()
    return any(pattern in lowered for pattern in EXTRA_DENY_SLUG_PATTERNS)


def is_argentina_slug(slug: str) -> bool:
    lowered = slug.lower()
    return any(marker in lowered for marker in ARGENTINA_SLUG_MARKERS)


def competition_allowed(
    *,
    slug: str,
    display_name: str,
    rules: CompetitionRules,
) -> bool:
    """Apply config allow/deny lists plus Argentina top-flight guards."""
    label = display_name or slug_to_label(slug)
    if is_denied_competition(label, rules.deny_patterns):
        return False
    if is_extra_denied_slug(slug):
        return False
    if not is_allowed_competition(label, rules.allow_patterns, rules.deny_patterns):
        return False
    if is_denied_competition(slug_to_label(slug), rules.deny_patterns):
        return False
    lowered = slug.lower()
    if ("primera-divisi" in lowered or "primera-division" in lowered) and "argentina" not in lowered:
        return False
    if "superliga" in lowered and "argentina" not in lowered:
        return False
    if "primera-a" in lowered and "argentina" not in lowered:
        return False
    return is_argentina_slug(slug) or _ambiguous_allowed_slug(slug)


def _ambiguous_allowed_slug(slug: str) -> bool:
    """Allowlisted labels without 'argentina' in slug (validated later via feed country)."""
    lowered = slug.lower()
    return any(
        token in lowered
        for token in (
            "superliga",
            "primera-division",
            "primera-divisi",
            "primera-a",
            "torneo-inicial",
            "torneo-final",
            "apertura",
            "clausura",
        )
    )


def parse_competition_url(url: str) -> tuple[str, str] | None:
    path = urlparse(url).path
    match = COMPETITION_PATH_RE.search(path)
    if not match:
        return None
    return match.group("slug"), match.group("tournament_id")


def parse_competition_path(path: str) -> tuple[str, str] | None:
    """Parse a Scoresway competition path (with or without host)."""
    if path.startswith("http"):
        return parse_competition_url(path)
    normalized = path if path.startswith("/") else f"/{path}"
    return parse_competition_url(f"https://www.scoresway.com{normalized}")


def discover_season_editions(
    page: Page,
    candidate: TournamentCandidate,
    rules: CompetitionRules,
) -> list[TournamentCandidate]:
    """Read the Season dropdown on a competition page and return all year editions."""
    fixtures_url = (
        f"{SCORESWAY_BASE}/soccer/{candidate.slug}/"
        f"{candidate.source_tournament_id}/fixtures"
    )
    goto_and_wait(page, fixtures_url, settle_ms=3_000)

    options = page.eval_on_selector_all(
        "select option",
        "els => els.map(e => ({text: (e.innerText || '').trim(), value: e.value}))",
    )

    editions: list[TournamentCandidate] = []
    seen: set[tuple[str, str]] = set()

    for option in options:
        label = str(option.get("text") or "")
        if not SEASON_OPTION_RE.match(label):
            continue
        parsed = parse_competition_path(str(option.get("value") or ""))
        if not parsed or parsed in seen:
            continue
        slug, tournament_id = parsed
        base_label = slug_to_label(slug)
        display = base_label if label in base_label else f"{base_label} {label}"
        if not competition_allowed(slug=slug, display_name=display, rules=rules):
            continue
        seen.add(parsed)
        editions.append(
            build_tournament_candidate(slug, tournament_id, display_name=display)
        )

    if not editions:
        return [candidate]
    return editions


def expand_candidates_with_seasons(
    page: Page,
    candidates: list[TournamentCandidate],
    rules: CompetitionRules,
    *,
    season_filter: str | None,
) -> list[TournamentCandidate]:
    """Expand each competition into all seasons listed in its Season dropdown."""
    expanded: list[TournamentCandidate] = []
    seen: set[tuple[str, str]] = set()

    for candidate in candidates:
        for edition in discover_season_editions(page, candidate, rules):
            key = (edition.slug, edition.source_tournament_id)
            if key in seen:
                continue
            if season_filter and edition.slug != season_filter:
                continue
            seen.add(key)
            expanded.append(edition)

    return sorted(expanded, key=lambda item: (item.slug, item.source_tournament_id))


def build_competition_results_url(slug: str, source_tournament_id: str) -> str:
    return f"{SCORESWAY_BASE}/soccer/{slug}/{source_tournament_id}/results"


def build_tournament_candidate(
    slug: str,
    source_tournament_id: str,
    *,
    display_name: str | None = None,
) -> TournamentCandidate:
    label = display_name or slug_to_label(slug)
    return TournamentCandidate(
        slug=slug,
        source_tournament_id=source_tournament_id,
        display_name=label,
        label_family=classify_label_family(label),
        source_url=build_competition_results_url(slug, source_tournament_id),
    )


def discover_tournament_candidates(
    rules: CompetitionRules,
    *,
    season_filter: str | None = None,
    headless: bool = True,
) -> list[TournamentCandidate]:
    """Enumerate primera-división Argentina tournaments from Scoresway."""
    seen: set[tuple[str, str]] = set()
    candidates: list[TournamentCandidate] = []

    with discovery_session(headless=headless) as (_, __, page):
        goto_and_wait(page, COMPETITIONS_URL)
        for href in collect_soccer_links(page):
            parsed = parse_competition_url(href)
            if not parsed:
                continue
            slug, tournament_id = parsed
            if (slug, tournament_id) in seen:
                continue
            display = slug_to_label(slug)
            if not competition_allowed(slug=slug, display_name=display, rules=rules):
                continue
            seen.add((slug, tournament_id))
            candidates.append(
                build_tournament_candidate(slug, tournament_id, display_name=display)
            )

    return sorted(candidates, key=lambda item: (item.slug, item.source_tournament_id))


def is_argentina_match_feed(match: dict[str, Any]) -> bool:
    info = match.get("matchInfo") or {}
    competition = info.get("competition") or {}
    country = competition.get("country") or {}
    return str(country.get("name") or "").lower() == "argentina"
