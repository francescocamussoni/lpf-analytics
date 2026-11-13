"""Unit tests for dual perspective capture, mirror copy, and reconcile."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from lpf.scraping.capture.process import (
    ProcessOutcome,
    match_capture_needs_fetch,
    process_one_match,
)
from lpf.scraping.catalog.db import open_catalog
from lpf.scraping.catalog.models import Coverage, MatchStatus
from lpf.scraping.domain.stage import MatchPlacement
from lpf.scraping.logutil import RunLogger
from lpf.scraping.normalize.events import build_delivery_document, sha256_json
from lpf.scraping.settings import build_settings
from lpf.scraping.store.json_layout import (
    copy_perspective_artifacts,
    perspective_artifacts_exist,
    relative_artifact_paths,
    write_perspective_artifacts,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
MATCH_ID = "4z5dp6mexzfv93ifk6viw7z84"
MATCH_URL = (
    "https://www.scoresway.com/en_GB/soccer/argentina-liga-profesional/"
    "2025/rosario-central-v-platense/4z5dp6mexzfv93ifk6viw7z84/match-summary"
)
SEASON = "argentina-liga-profesional"
TEAM = "rosario-central"
RIVAL = "platense"
KICKOFF = "2025-03-10"
_PLACEMENT = MatchPlacement("2025", "apertura", "fecha-10")


@pytest.fixture
def payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def settings(tmp_path: Path):
    return build_settings(data_dir=tmp_path)


@pytest.fixture
def catalog(settings):
    cat = open_catalog(settings)
    yield cat
    cat.close()


@pytest.fixture
def logger(settings):
    return RunLogger(settings, "test-run", "logs/test.jsonl")


def _seed_match(catalog, *, home_slug: str = TEAM, away_slug: str = RIVAL) -> None:
    catalog.ensure_tournament(
        source_tournament_id="comp-lp",
        slug=SEASON,
        display_name="Liga Profesional",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-lp",
        kickoff_date=KICKOFF,
        home_team="Rosario Central",
        away_team="Platense",
        home_team_slug=home_slug,
        away_team_slug=away_slug,
        venue_role="home",
        opponent="Platense",
        match_url=MATCH_URL,
        match_status=MatchStatus.FINISHED,
    )


def _write_perspective(
    settings,
    catalog,
    payload: dict,
    team_slug: str,
    rival_slug: str,
) -> tuple[str, str]:
    raw_sha = sha256_json(payload)
    events_relpath, raw_relpath = relative_artifact_paths(
        settings, SEASON, team_slug, rival_slug, KICKOFF, MATCH_ID
    )
    delivery = build_delivery_document(
        payload,
        match_url=MATCH_URL,
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    delivery["storage_perspective"] = {
        "team_slug": team_slug,
        "rival_slug": rival_slug,
    }
    write_perspective_artifacts(
        settings,
        season_slug=SEASON,
        team_slug=team_slug,
        rival_slug=rival_slug,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        raw_payload=payload,
        delivery_document=delivery,
    )
    catalog.upsert_perspective_stub(
        source_match_id=MATCH_ID,
        team_slug=team_slug,
        rival_slug=rival_slug,
    )
    catalog.record_perspective_success(
        source_match_id=MATCH_ID,
        team_slug=team_slug,
        rival_slug=rival_slug,
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        raw_path=raw_relpath,
        raw_sha256=raw_sha,
        event_count=len(delivery["events"]),
    )
    return events_relpath, raw_relpath


def test_copy_perspective_artifacts_updates_delivery_paths(
    settings, catalog, payload
) -> None:
    _write_perspective(settings, catalog, payload, TEAM, RIVAL)

    copy_perspective_artifacts(
        settings,
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        from_team=TEAM,
        from_rival=RIVAL,
        to_team=RIVAL,
        to_rival=TEAM,
    )

    assert perspective_artifacts_exist(
        settings, SEASON, RIVAL, TEAM, KICKOFF, MATCH_ID
    )
    events_path = (
        settings.events_dir
        / SEASON
        / RIVAL
        / TEAM
        / KICKOFF
        / f"{MATCH_ID}.events.json"
    )
    raw_path = (
        settings.raw_dir
        / SEASON
        / RIVAL
        / TEAM
        / KICKOFF
        / f"{MATCH_ID}.matchevent.json"
    )
    doc = json.loads(events_path.read_text(encoding="utf-8"))
    assert "raw_relpath" not in doc["provenance"]
    assert "raw_sha256" not in doc["provenance"]
    assert doc["storage_perspective"] == {
        "team_slug": RIVAL,
        "rival_slug": TEAM,
    }
    assert raw_path.read_bytes() == (
        settings.raw_dir
        / SEASON
        / TEAM
        / RIVAL
        / KICKOFF
        / f"{MATCH_ID}.matchevent.json"
    ).read_bytes()


def test_dual_perspective_without_team_filter_writes_mirror(
    settings, catalog, logger, payload
) -> None:
    result = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
    )

    assert result.outcome == ProcessOutcome.OK
    assert perspective_artifacts_exist(
        settings, SEASON, TEAM, RIVAL, KICKOFF, MATCH_ID
    )
    assert perspective_artifacts_exist(
        settings, SEASON, RIVAL, TEAM, KICKOFF, MATCH_ID
    )

    primary = catalog.get_perspective(MATCH_ID, TEAM, RIVAL)
    mirror = catalog.get_perspective(MATCH_ID, RIVAL, TEAM)
    assert primary is not None and mirror is not None
    assert primary["raw_sha256"] == mirror["raw_sha256"]


def test_partial_mirror_completed_via_copy_without_refetch(
    settings, catalog, logger, payload
) -> None:
    _seed_match(catalog)
    _write_perspective(settings, catalog, payload, TEAM, RIVAL)

    assert match_capture_needs_fetch(catalog, settings, MATCH_ID, season_slug=SEASON) is False

    with patch("lpf.scraping.capture.process.capture_matchevent_payload") as mock_capture:
        result = process_one_match(
            catalog,
            settings,
            logger,
            match_url=MATCH_URL,
            season_slug=SEASON,
            source_match_id=MATCH_ID,
        )

    mock_capture.assert_not_called()
    assert result.outcome == ProcessOutcome.OK
    assert perspective_artifacts_exist(
        settings, SEASON, RIVAL, TEAM, KICKOFF, MATCH_ID
    )


def test_reconcile_imports_orphan_perspective_files(
    settings, catalog, payload
) -> None:
    raw_sha = sha256_json(payload)
    _events_relpath, raw_relpath = relative_artifact_paths(
        settings, SEASON, TEAM, RIVAL, KICKOFF, MATCH_ID
    )
    delivery = build_delivery_document(
        payload,
        match_url=MATCH_URL,
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    delivery["storage_perspective"] = {"team_slug": TEAM, "rival_slug": RIVAL}
    write_perspective_artifacts(
        settings,
        season_slug=SEASON,
        team_slug=TEAM,
        rival_slug=RIVAL,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        raw_payload=payload,
        delivery_document=delivery,
    )

    stats = catalog.reconcile_filesystem()
    assert stats.imported_from_disk == 1
    row = catalog.get_perspective(MATCH_ID, TEAM, RIVAL)
    assert row is not None
    assert row["coverage"] == Coverage.COMPLETE.value
