"""Normalize matchevent feed payloads into delivery documents."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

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


def build_delivery_document(
    payload: dict[str, Any],
    *,
    match_url: str,
    raw_relpath: str,
    raw_sha256: str,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
    coverage: str = "complete",
    coverage_reason: str | None = None,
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

    if coverage == "complete" and not events:
        coverage = "partial"
        coverage_reason = coverage_reason or "Feed sin eventos"

    return {
        "source": SOURCE_NAME,
        "source_match_id": source_match_id,
        "source_tournament_id": (match_info.get("competition") or {}).get("id"),
        "season_slug": season_slug,
        "kickoff_date": kickoff_date,
        "home_team": home_team,
        "away_team": away_team,
        "venue_role": venue_role,
        "coverage": coverage,
        "coverage_reason": coverage_reason,
        "quality_flags": [],
        "provenance": {
            "match_url": match_url,
            "feed": FEED_ID,
            "extracted_at": datetime.now(timezone.utc).isoformat(),
            "raw_relpath": raw_relpath,
            "raw_sha256": raw_sha256,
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
    resolved_date = kickoff_date or _parse_kickoff_date(match_info) or datetime.now(timezone.utc).strftime(
        "%Y-%m-%d"
    )
    return {
        "source_match_id": str(resolved_id),
        "season_slug": resolved_season,
        "kickoff_date": resolved_date,
    }
