"""Normalize matchevent feed payloads into delivery documents."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from lpf.scraping.domain.stage import MatchPlacement

SOURCE_NAME = "scoresway-matchevent"
FEED_ID = "api.performfeed.com/soccerdata/matchevent"


def sha256_json(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def extract_match_id_from_url(match_url: str) -> str | None:
    """Pull the trailing opaque id segment from a Scoresway match URL."""
    path = urlparse(match_url).path.rstrip("/")
    parts = [p for p in path.split("/") if p]
    if not parts:
        return None
    # .../match/<teams>/<match_id>/match-summary
    for idx, part in enumerate(parts):
        if part == "match" and idx + 2 < len(parts):
            if parts[idx + 1] == "view":
                return parts[idx + 2]
            return parts[idx + 2]
    return parts[-1] if parts else None


def extract_season_slug_from_url(match_url: str) -> str | None:
    path = urlparse(match_url).path
    match = re.search(r"/soccer/([^/]+)/", path)
    return match.group(1) if match else None


def _parse_kickoff_date(match_info: dict[str, Any]) -> str | None:
    raw = match_info.get("date") or match_info.get("localDate")
    if not raw:
        return None
    text = str(raw)
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    return None


def extract_raw_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the event list from common Perform/Opta matchevent shapes."""
    live_data = payload.get("liveData")
    if isinstance(live_data, dict):
        events = live_data.get("event")
        if isinstance(events, list):
            return [e for e in events if isinstance(e, dict)]
        details = live_data.get("matchDetails")
        if isinstance(details, dict):
            nested = details.get("event")
            if isinstance(nested, list):
                return [e for e in nested if isinstance(e, dict)]
    top = payload.get("event")
    if isinstance(top, list):
        return [e for e in top if isinstance(e, dict)]
    return []


def normalize_event(raw: dict[str, Any], seq: int) -> dict[str, Any]:
    qualifiers = raw.get("qualifier")
    if qualifiers is None:
        qualifiers = raw.get("qualifiers")
    if not isinstance(qualifiers, list):
        qualifiers = []

    event_id = raw.get("id") or raw.get("eventId")
    return {
        "event_id": str(event_id) if event_id is not None else None,
        "seq": seq,
        "period": raw.get("periodId"),
        "minute": raw.get("timeMin"),
        "second": raw.get("timeSec"),
        "type_id": raw.get("typeId"),
        "type_name": raw.get("typeName"),
        "team_id": raw.get("contestantId") or raw.get("teamId"),
        "player_id": raw.get("playerId"),
        "x": raw.get("x"),
        "y": raw.get("y"),
        "qualifiers": qualifiers,
        "raw": raw,
    }


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _scores_from_payload(payload: dict[str, Any]) -> tuple[int | None, int | None]:
    """Read official FT scores from the matchevent feed, if present."""
    live_data = payload.get("liveData")
    if not isinstance(live_data, dict):
        live_data = {}
    details = live_data.get("matchDetails")
    if not isinstance(details, dict):
        details = {}
    scores = details.get("scores")
    if not isinstance(scores, dict):
        scores = {}
    total = scores.get("total") or scores.get("ft") or {}
    if not isinstance(total, dict):
        total = {}
    return _int_or_none(total.get("home")), _int_or_none(total.get("away"))


def resolve_official_scores(
    feed_home: int | None,
    feed_away: int | None,
    catalog_home: int | None = None,
    catalog_away: int | None = None,
) -> tuple[int | None, int | None]:
    """Pick the official full-time score.

    A complete feed pair wins. Otherwise a complete catalog pair (fixtures /
    calendar) is used. Never reconstructed from shot or goal events, so own
    goals stay in the score even when they are absent from a shot map.
    """
    if feed_home is not None and feed_away is not None:
        return feed_home, feed_away
    if catalog_home is not None and catalog_away is not None:
        return catalog_home, catalog_away
    return feed_home, feed_away


_AFTER_KICKOFF = re.compile(r'("kickoff_date"\s*:\s*"[^"]*"\s*,)', re.MULTILINE)
_AFTER_MATCH_ID = re.compile(r'("source_match_id"\s*:\s*"[^"]*"\s*,)', re.MULTILINE)


def _score_field_in_text(text: str, key: str) -> tuple[bool, int | None]:
    match = re.search(rf'"{key}"\s*:\s*(null|-?\d+)', text)
    if not match:
        return False, None
    token = match.group(1)
    if token == "null":
        return True, None
    return True, int(token)


def _replace_score_field(text: str, key: str, value: int) -> str:
    return re.sub(
        rf'("{key}"\s*:\s*)(null|-?\d+)',
        rf"\g<1>{value}",
        text,
        count=1,
    )


def _insert_score_fields(text: str, home: int, away: int) -> str:
    block = f'\n  "score_home": {home},\n  "score_away": {away},'
    if _AFTER_KICKOFF.search(text):
        return _AFTER_KICKOFF.sub(rf"\1{block}", text, count=1)
    if _AFTER_MATCH_ID.search(text):
        return _AFTER_MATCH_ID.sub(rf"\1{block}", text, count=1)
    compact = re.search(r'("source_match_id"\s*:\s*"[^"]*")(\s*})', text)
    if compact:
        return (
            text[: compact.end(1)]
            + f', "score_home": {home}, "score_away": {away}'
            + compact.group(2)
        )
    return text.replace("{", "{\n  " + f'"score_home": {home},\n  "score_away": {away},', 1)


def patch_delivery_official_scores(
    events_path: Path,
    catalog_home: int | None,
    catalog_away: int | None,
) -> bool:
    """Write catalog FT scores onto a delivery when it lacks a complete pair.

    Edits the JSON text in place so large event arrays are not re-serialized.
    Returns True when the file was updated.
    """
    if catalog_home is None or catalog_away is None or not events_path.is_file():
        return False
    try:
        text = events_path.read_text(encoding="utf-8")
    except OSError:
        return False
    _, feed_home = _score_field_in_text(text, "score_home")
    _, feed_away = _score_field_in_text(text, "score_away")
    has_home, _ = _score_field_in_text(text, "score_home")
    has_away, _ = _score_field_in_text(text, "score_away")
    resolved_home, resolved_away = resolve_official_scores(
        feed_home,
        feed_away,
        catalog_home,
        catalog_away,
    )
    if resolved_home is None or resolved_away is None:
        return False
    if has_home and has_away and feed_home == resolved_home and feed_away == resolved_away:
        return False
    if has_home and has_away:
        updated = _replace_score_field(text, "score_home", resolved_home)
        updated = _replace_score_field(updated, "score_away", resolved_away)
    else:
        updated = _insert_score_fields(text, resolved_home, resolved_away)
    if updated == text:
        return False
    events_path.write_text(updated, encoding="utf-8")
    return True


def _match_id_from_events_path(path: Path) -> str:
    name = path.name
    suffix = ".events.json"
    if name.endswith(suffix):
        return name[: -len(suffix)]
    return path.stem


def backfill_events_official_scores(
    events_dir: Path,
    scores_by_match_id: dict[str, tuple[int, int]],
) -> int:
    """Patch ``score_home`` / ``score_away`` on existing ``*.events.json`` files."""
    from lpf.core.paths import event_phase_dirs

    updated = 0
    if not scores_by_match_id:
        return 0
    roots: list[Path] = []
    if events_dir.is_dir():
        roots.append(events_dir)
    for _year, base in event_phase_dirs(events_dir.parent):
        if base not in roots and events_dir not in base.parents:
            roots.append(base)
    for root in roots:
        updated += _backfill_scores_in(root, scores_by_match_id)
    return updated


def _backfill_scores_in(
    events_dir: Path,
    scores_by_match_id: dict[str, tuple[int, int]],
) -> int:
    updated = 0
    if not events_dir.is_dir():
        return 0
    for path in events_dir.rglob("*.events.json"):
        pair = scores_by_match_id.get(_match_id_from_events_path(path))
        if pair is None:
            continue
        if patch_delivery_official_scores(path, pair[0], pair[1]):
            updated += 1
    return updated


def build_delivery_document(
    payload: dict[str, Any],
    *,
    match_url: str,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
    placement: MatchPlacement,
    stage_name: str,
    week: str | None,
    coverage: str = "complete",
    coverage_reason: str | None = None,
    score_home: int | None = None,
    score_away: int | None = None,
) -> dict[str, Any]:
    match_info = payload.get("matchInfo") or {}
    contestants = match_info.get("contestant") or []
    home_team = ""
    away_team = ""
    venue_role = None
    for team in contestants:
        if not isinstance(team, dict):
            continue
        name = team.get("name") or team.get("shortName") or ""
        position = (team.get("position") or "").lower()
        if position == "home":
            home_team = name
        elif position == "away":
            away_team = name
    if home_team and "rosario central" in home_team.lower():
        venue_role = "home"
    elif away_team and "rosario central" in away_team.lower():
        venue_role = "away"

    raw_events = extract_raw_events(payload)
    events = [normalize_event(item, idx) for idx, item in enumerate(raw_events)]
    feed_home, feed_away = _scores_from_payload(payload)
    score_home, score_away = resolve_official_scores(
        feed_home,
        feed_away,
        score_home,
        score_away,
    )

    if coverage == "complete" and not events:
        coverage = "partial"
        coverage_reason = coverage_reason or "Feed sin eventos"

    return {
        "source": SOURCE_NAME,
        "source_match_id": source_match_id,
        "source_tournament_id": (match_info.get("competition") or {}).get("id"),
        "season_slug": season_slug,
        "anio": placement.anio,
        "torneo": placement.torneo,
        "jornada": placement.jornada,
        "stage_name": stage_name,
        "week": week,
        "kickoff_date": kickoff_date,
        "home_team": home_team,
        "away_team": away_team,
        "score_home": score_home,
        "score_away": score_away,
        "venue_role": venue_role,
        "coverage": coverage,
        "coverage_reason": coverage_reason,
        "quality_flags": [],
        "provenance": {
            "match_url": match_url,
            "feed": FEED_ID,
            "extracted_at": datetime.now(UTC).isoformat(),
        },
        "events": events,
    }


def metadata_from_payload(
    payload: dict[str, Any],
    *,
    match_url: str,
    season_slug: str | None = None,
    source_match_id: str | None = None,
    kickoff_date: str | None = None,
) -> dict[str, str]:
    match_info = payload.get("matchInfo") or {}
    resolved_id = source_match_id or match_info.get("id") or extract_match_id_from_url(match_url)
    if not resolved_id:
        raise ValueError("No se pudo determinar source_match_id")

    resolved_season = season_slug or extract_season_slug_from_url(match_url) or "manual-run"
    resolved_date = kickoff_date or _parse_kickoff_date(match_info) or datetime.now(UTC).strftime(
        "%Y-%m-%d"
    )
    return {
        "source_match_id": str(resolved_id),
        "season_slug": resolved_season,
        "kickoff_date": resolved_date,
    }
