"""Unit tests for matchevent normalization."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.scraping.domain.stage import MatchPlacement
from lpf.scraping.normalize.events import (
    build_delivery_document,
    extract_raw_events,
    metadata_from_payload,
    normalize_event,
)

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
MATCH_URL = (
    "https://www.scoresway.com/en_GB/soccer/argentina-liga-profesional/"
    "2025/rosario-central-v-platense/4z5dp6mexzfv93ifk6viw7z84/match-summary"
)


def _load_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_extract_raw_events_count() -> None:
    payload = _load_fixture()
    events = extract_raw_events(payload)
    assert len(events) == 3


def test_normalize_event_seq_and_coordinates() -> None:
    payload = _load_fixture()
    raw = extract_raw_events(payload)[0]
    normalized = normalize_event(raw, seq=0)

    assert normalized["seq"] == 0
    assert normalized["event_id"] == "101"
    assert normalized["period"] == 1
    assert normalized["minute"] == 0
    assert normalized["second"] == 0
    assert normalized["type_id"] == 32
    assert normalized["team_id"] == "team-home-1"
    assert normalized["player_id"] == "player-1"
    assert normalized["x"] == 50.1
    assert normalized["y"] == 50.2


def test_normalize_event_qualifiers_passthrough() -> None:
    payload = _load_fixture()
    raw = extract_raw_events(payload)[1]
    normalized = normalize_event(raw, seq=1)

    assert len(normalized["qualifiers"]) == 1
    assert normalized["qualifiers"][0]["qualifierId"] == 102
    assert normalized["qualifiers"][0]["value"] == "High"
    assert normalized["raw"] == raw


def test_build_delivery_document_provenance() -> None:
    payload = _load_fixture()
    doc = build_delivery_document(
        payload,
        match_url=MATCH_URL,
        season_slug="argentina-liga-profesional",
        kickoff_date="2025-03-10",
        source_match_id="4z5dp6mexzfv93ifk6viw7z84",
        placement=MatchPlacement("2025", "apertura", "fecha-01"),
        stage_name="1st Phase",
        week="1",
    )

    assert doc["source"] == "scoresway-matchevent"
    assert doc["source_match_id"] == "4z5dp6mexzfv93ifk6viw7z84"
    assert doc["season_slug"] == "argentina-liga-profesional"
    assert doc["kickoff_date"] == "2025-03-10"
    assert doc["home_team"] == "Rosario Central"
    assert doc["away_team"] == "Platense"
    assert doc["venue_role"] == "home"
    assert doc["coverage"] == "complete"
    assert len(doc["events"]) == 3
    assert doc["events"][2]["seq"] == 2
    assert doc["provenance"]["match_url"] == MATCH_URL
    assert "raw_relpath" not in doc["provenance"]
    assert "raw_sha256" not in doc["provenance"]
    assert "matchevent" in doc["provenance"]["feed"]


def test_delivery_records_placement_without_raw_path():
    from lpf.scraping.domain.stage import MatchPlacement
    from lpf.scraping.normalize.events import build_delivery_document

    payload = {
        "matchInfo": {
            "contestant": [
                {"name": "San Lorenzo", "position": "home"},
                {"name": "Deportivo Riestra", "position": "away"},
            ]
        },
        "liveData": {"event": [{"id": 1, "typeId": 1}]},
    }
    doc = build_delivery_document(
        payload,
        match_url="https://www.scoresway.com/match/abc",
        season_slug="unused",
        kickoff_date="2025-04-20",
        source_match_id="abc",
        placement=MatchPlacement("2025", "apertura", "fecha-14"),
        stage_name="1st Phase",
        week="14",
    )
    assert doc["anio"] == "2025"
    assert doc["torneo"] == "apertura"
    assert doc["jornada"] == "fecha-14"
    assert doc["stage_name"] == "1st Phase"
    assert doc["week"] == "14"
    assert doc["kickoff_date"] == "2025-04-20"
    assert "raw_relpath" not in doc["provenance"]
    assert "raw_sha256" not in doc["provenance"]
    assert doc["provenance"]["match_url"].endswith("/abc")


def test_metadata_from_payload() -> None:
    payload = _load_fixture()
    meta = metadata_from_payload(payload, match_url=MATCH_URL)

    assert meta["source_match_id"] == "4z5dp6mexzfv93ifk6viw7z84"
    assert meta["season_slug"] == "argentina-liga-profesional"
    assert meta["kickoff_date"] == "2025-03-10"
