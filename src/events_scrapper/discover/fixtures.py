"""Fixture discovery and catalog upsert for allowlisted league matches."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from events_scrapper.catalog.db import Catalog
from events_scrapper.catalog.models import MatchStatus
from events_scrapper.config import CompetitionRules, Settings
from events_scrapper.discover.browser import (
    SCORESWAY_BASE,
    collect_soccer_links,
    discovery_session,
    goto_and_wait,
    parse_jsonp,
)
from events_scrapper.discover.competitions import (
    TournamentCandidate,
    build_competition_results_url,
    competition_allowed,
    discover_tournament_candidates,
    expand_candidates_with_seasons,
    is_argentina_match_feed,
    parse_competition_url,
    slug_to_label,
)
from events_scrapper.domain.names import (
    TeamSlugRegistry,
    classify_label_family,
    slugify_team,
)
from events_scrapper.logutil import RunLogger

ROSARIO_TEAM_SLUG = "ca-rosario-central"


@dataclass
class DiscoveredMatch:
    source_match_id: str
    source_tournament_id: str
    season_slug: str
    kickoff_date: str
    home_team: str
    away_team: str
    home_team_slug: str
    away_team_slug: str
    venue_role: str
    opponent: str
    match_status: MatchStatus
    match_url: str
    score_home: int | None = None
    score_away: int | None = None


@dataclass
class DiscoveryResult:
    tournaments: list[TournamentCandidate]
    matches: list[DiscoveredMatch]


def _parse_kickoff_date(match_info: dict[str, Any]) -> str:
    local_date = match_info.get("localDate")
    if local_date:
        return str(local_date)[:10]
    raw = match_info.get("date")
    if raw:
        return str(raw)[:10]
    return "1970-01-01"


def _parse_match_status(live_data: dict[str, Any]) -> MatchStatus:
    details = live_data.get("matchDetails") or {}
    raw = str(details.get("matchStatus") or details.get("periodId") or "").lower()
    if raw in {"played", "awarded", "finished"}:
        return MatchStatus.FINISHED
    if raw in {"playing", "live"}:
        return MatchStatus.LIVE
    if raw in {"postponed", "suspended"}:
        return MatchStatus.POSTPONED
    if raw in {"cancelled", "canceled"}:
        return MatchStatus.CANCELLED
    if raw in {"abandoned"}:
        return MatchStatus.ABANDONED
    return MatchStatus.SCHEDULED


def _parse_scores(live_data: dict[str, Any]) -> tuple[int | None, int | None]:
    details = live_data.get("matchDetails") or {}
    scores = details.get("scores") or {}
    total = scores.get("total") or scores.get("ft") or {}
    home = total.get("home")
    away = total.get("away")
    return (
        int(home) if home is not None else None,
        int(away) if away is not None else None,
    )


def _teams_from_match_info(
    match_info: dict[str, Any],
) -> tuple[str, str, str | None, str | None]:
    home = ""
    away = ""
    home_id: str | None = None
    away_id: str | None = None
    for team in match_info.get("contestant") or []:
        if not isinstance(team, dict):
            continue
        name = str(team.get("name") or team.get("shortName") or "")
        team_id = team.get("id")
        contestant_id = str(team_id) if team_id else None
        position = str(team.get("position") or "").lower()
        if position == "home":
            home = name
            home_id = contestant_id
        elif position == "away":
            away = name
            away_id = contestant_id
    return home, away, home_id, away_id


def build_match_url(season_slug: str, source_tournament_id: str, source_match_id: str) -> str:
    return (
        f"{SCORESWAY_BASE}/soccer/{season_slug}/{source_tournament_id}/"
        f"match/view/{source_match_id}/match-summary"
    )


def match_record_from_feed(
    match: dict[str, Any],
    *,
    season_slug: str,
    source_tournament_id: str | None = None,
    slug_registry: TeamSlugRegistry | None = None,
) -> DiscoveredMatch | None:
    if not is_argentina_match_feed(match):
        return None
    info = match.get("matchInfo") or {}

    tournament = info.get("tournamentCalendar") or {}
    resolved_tournament_id = str(tournament.get("id") or "")
    if source_tournament_id and resolved_tournament_id != source_tournament_id:
        return None

    home, away, home_id, away_id = _teams_from_match_info(info)
    if not home or not away:
        return None

    registry = slug_registry or TeamSlugRegistry()
    home_slug = registry.slug_for(home, home_id)
    away_slug = registry.slug_for(away, away_id)

    # Deprecated columns kept for schema compatibility (fixture home/away anchor).
    venue_role = "home"
    opponent = away

    source_tournament_id_val = str(tournament.get("id") or "")
    source_match_id = str(info.get("id") or "")
    if not source_tournament_id_val or not source_match_id:
        return None

    live_data = match.get("liveData") or {}
    score_home, score_away = _parse_scores(live_data)
    return DiscoveredMatch(
        source_match_id=source_match_id,
        source_tournament_id=source_tournament_id_val,
        season_slug=season_slug,
        kickoff_date=_parse_kickoff_date(info),
        home_team=home,
        away_team=away,
        home_team_slug=home_slug,
        away_team_slug=away_slug,
        venue_role=venue_role,
        opponent=opponent,
        match_status=_parse_match_status(live_data),
        match_url=build_match_url(season_slug, source_tournament_id_val, source_match_id),
        score_home=score_home,
        score_away=score_away,
    )


def tournament_from_feed(
    match: dict[str, Any],
    *,
    season_slug: str,
) -> TournamentCandidate | None:
    info = match.get("matchInfo") or {}
    competition = info.get("competition") or {}
    calendar = info.get("tournamentCalendar") or {}
    if not is_argentina_match_feed(match):
        return None
    comp_name = str(competition.get("knownName") or competition.get("name") or season_slug)
    edition = str(calendar.get("name") or "").strip()
    display_name = f"{comp_name} {edition}".strip() if edition else comp_name
    tournament_id = str(calendar.get("id") or "")
    if not tournament_id:
        return None
    return TournamentCandidate(
        slug=season_slug,
        source_tournament_id=tournament_id,
        display_name=display_name,
        label_family=classify_label_family(comp_name),
        source_url=build_competition_results_url(season_slug, tournament_id),
    )


def _parse_match_list_payload(response) -> list[dict[str, Any]]:
    """Return match dicts from a Perform match-list JSONP response, or []."""
    if "soccerdata/match/" not in response.url or response.status != 200:
        return []
    try:
        payload = parse_jsonp(response.text())
    except (ValueError, TypeError, PlaywrightError):
        return []
    matches = payload.get("match")
    if not isinstance(matches, list):
        return []
    return [item for item in matches if isinstance(item, dict)]


def collect_matches_from_results_page(page: Page, results_url: str) -> list[dict[str, Any]]:
    collected_by_id: dict[str, dict[str, Any]] = {}

    def on_response(response) -> None:
        for item in _parse_match_list_payload(response):
            match_id = (item.get("matchInfo") or {}).get("id")
            if match_id:
                collected_by_id[str(match_id)] = item

    page.on("response", on_response)
    goto_and_wait(page, results_url, settle_ms=8_000)
    return list(collected_by_id.values())


def find_rosario_team_competition_links(page: Page) -> list[tuple[str, str]]:
    """Return (slug, tournament_id) pairs linked from an RC team page."""
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for href in collect_soccer_links(page):
        if f"/teams/{ROSARIO_TEAM_SLUG}/" not in href:
            continue
        base = href.split(f"/teams/{ROSARIO_TEAM_SLUG}/")[0]
        parsed = parse_competition_url(f"{base}/results")
        if parsed and parsed not in seen:
            seen.add(parsed)
            found.append(parsed)
    return found


def augment_candidates_from_rc_navigation(
    page: Page,
    candidates: list[TournamentCandidate],
    rules: CompetitionRules,
    *,
    season_filter: str | None,
) -> list[TournamentCandidate]:
    augmented = list(candidates)
    seen = {(c.slug, c.source_tournament_id) for c in candidates}
    for candidate in candidates:
        teams_url = (
            f"{SCORESWAY_BASE}/soccer/{candidate.slug}/"
            f"{candidate.source_tournament_id}/teams"
        )
        goto_and_wait(page, teams_url, settle_ms=2_500)
        rc_url = next(
            (
                href
                for href in collect_soccer_links(page)
                if f"/teams/{ROSARIO_TEAM_SLUG}/" in href
            ),
            None,
        )
        if not rc_url:
            continue
        goto_and_wait(page, rc_url, settle_ms=2_500)
        for slug, tournament_id in find_rosario_team_competition_links(page):
            if (slug, tournament_id) in seen:
                continue
            display = slug_to_label(slug)
            if not competition_allowed(slug=slug, display_name=display, rules=rules):
                continue
            seen.add((slug, tournament_id))
            augmented.append(
                TournamentCandidate(
                    slug=slug,
                    source_tournament_id=tournament_id,
                    display_name=display,
                    label_family=classify_label_family(display),
                    source_url=build_competition_results_url(slug, tournament_id),
                )
            )
    return augmented


def discover_fixtures_for_tournament(
    page: Page,
    candidate: TournamentCandidate,
) -> tuple[TournamentCandidate | None, list[DiscoveredMatch]]:
    results_url = build_competition_results_url(candidate.slug, candidate.source_tournament_id)
    raw_matches = collect_matches_from_results_page(page, results_url)
    if not raw_matches:
        return None, []

    tournament: TournamentCandidate | None = None
    discovered: list[DiscoveredMatch] = []
    seen_ids: set[str] = set()
    slug_registry = TeamSlugRegistry()
    for raw in raw_matches:
        if tournament is None:
            tournament = tournament_from_feed(raw, season_slug=candidate.slug) or candidate
        record = match_record_from_feed(
            raw,
            season_slug=candidate.slug,
            source_tournament_id=candidate.source_tournament_id,
            slug_registry=slug_registry,
        )
        if record and record.source_match_id not in seen_ids:
            seen_ids.add(record.source_match_id)
            discovered.append(record)
    return tournament, discovered


def upsert_discovery(
    catalog: Catalog,
    tournaments: list[TournamentCandidate],
    matches: list[DiscoveredMatch],
) -> tuple[int, int]:
    """Persist tournaments and matches without inventing seasons or resetting coverage."""
    tournament_ids = {t.source_tournament_id for t in tournaments}
    for tournament in tournaments:
        catalog.ensure_tournament(
            source_tournament_id=tournament.source_tournament_id,
            slug=tournament.slug,
            display_name=tournament.display_name,
            label_family=tournament.label_family,
            source_url=tournament.source_url,
        )

    for match in matches:
        if match.source_tournament_id not in tournament_ids:
            catalog.ensure_tournament(
                source_tournament_id=match.source_tournament_id,
                slug=match.season_slug,
                display_name=slug_to_label(match.season_slug),
                label_family=classify_label_family(slug_to_label(match.season_slug)),
                source_url=build_competition_results_url(
                    match.season_slug, match.source_tournament_id
                ),
            )
        catalog.upsert_match_stub(
            source_match_id=match.source_match_id,
            source_tournament_id=match.source_tournament_id,
            kickoff_date=match.kickoff_date,
            home_team=match.home_team,
            away_team=match.away_team,
            home_team_slug=match.home_team_slug,
            away_team_slug=match.away_team_slug,
            venue_role=match.venue_role,
            opponent=match.opponent,
            match_url=match.match_url,
            match_status=match.match_status,
        )
        if match.score_home is not None or match.score_away is not None:
            catalog.update_match_scores(
                match.source_match_id,
                score_home=match.score_home,
                score_away=match.score_away,
            )

    return len(tournaments), len(matches)


def _match_in_team_filter(
    match: DiscoveredMatch,
    team_filter: list[str] | None,
) -> bool:
    if not team_filter:
        return True
    filt = set(team_filter)
    return match.home_team_slug in filt or match.away_team_slug in filt


def run_discovery(
    catalog: Catalog,
    settings: Settings,
    logger: RunLogger,
    rules: CompetitionRules,
    *,
    season_filter: str | None = None,
    team_filter: list[str] | None = None,
    headless: bool = True,
) -> DiscoveryResult:
    """Discover tournaments and league fixtures, upserting into the catalog."""
    effective_team_filter = team_filter if team_filter is not None else settings.team_filter
    candidates = discover_tournament_candidates(
        rules, season_filter=season_filter, headless=headless
    )
    logger.info(
        f"Competencias candidatas: {len(candidates)}",
        phase="discover",
    )

    tournaments: list[TournamentCandidate] = []
    matches: list[DiscoveredMatch] = []
    seen_match_ids: set[str] = set()

    with discovery_session(headless=headless) as (_, __, page):
        candidates = augment_candidates_from_rc_navigation(
            page,
            candidates,
            rules,
            season_filter=season_filter,
        )
        candidates = expand_candidates_with_seasons(
            page,
            candidates,
            rules,
            season_filter=season_filter,
        )

        for candidate in candidates:
            logger.info(
                f"Descubriendo {candidate.display_name} [{candidate.slug}]",
                phase="discover",
            )
            tournament, fixture_rows = discover_fixtures_for_tournament(page, candidate)
            if not tournament or not fixture_rows:
                logger.warning(
                    f"Sin partidos en {candidate.slug}",
                    phase="discover",
                )
                continue
            tournaments.append(tournament)
            for row in fixture_rows:
                if row.source_match_id in seen_match_ids:
                    continue
                if not _match_in_team_filter(row, effective_team_filter):
                    continue
                seen_match_ids.add(row.source_match_id)
                matches.append(row)
            logger.info(
                f"{len(fixture_rows)} partidos en {candidate.slug}",
                phase="discover",
            )

    upsert_discovery(catalog, tournaments, matches)
    return DiscoveryResult(tournaments=tournaments, matches=matches)
