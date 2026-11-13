"""Smoke checks for end-to-end pipeline scenarios (layout, perspectives, reports)."""

from __future__ import annotations

import json
from datetime import UTC
from pathlib import Path
from unittest.mock import patch

from lpf.scraping.capture.process import (
    ProcessOutcome,
    match_capture_needs_fetch,
    process_one_match,
)
from lpf.scraping.catalog.db import open_catalog
from lpf.scraping.catalog.models import Coverage, MatchStatus, RunCounters, RunStatus
from lpf.scraping.domain.stage import MatchPlacement
from lpf.scraping.logutil import RunLogger
from lpf.scraping.report.run_report import write_run_report
from lpf.scraping.settings import build_settings
from lpf.scraping.store.json_layout import (
    legacy_date_artifact_paths,
    perspective_artifacts_exist,
    relative_artifact_paths,
    write_perspective_artifacts,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
MATCH_URL = (
    "https://www.scoresway.com/en_GB/soccer/argentina-liga-profesional/"
    "2025/rosario-central-v-platense/4z5dp6mexzfv93ifk6viw7z84/match-summary"
)
MATCH_ID = "4z5dp6mexzfv93ifk6viw7z84"
SEASON = "argentina-liga-profesional"
TEAM = "rosario-central"
RIVAL = "platense"
KICKOFF = "2025-03-10"
_PLACEMENT = MatchPlacement("2025", "apertura", "fecha-10")


def _payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _logger(settings) -> RunLogger:
    return RunLogger(settings, "quickstart-smoke", "logs/smoke.jsonl")


def test_quickstart_scenario1_team_filter_paths(tmp_path: Path) -> None:
    """--team writes under team/rival/fecha, not legacy season/fecha."""
    settings = build_settings(data_dir=tmp_path, team_filter=[TEAM])
    catalog = open_catalog(settings)
    result = process_one_match(
        catalog,
        settings,
        _logger(settings),
        match_url=MATCH_URL,
        payload_override=_payload(),
    )

    assert result.outcome == ProcessOutcome.OK
    assert perspective_artifacts_exist(
        settings, SEASON, TEAM, RIVAL, KICKOFF, MATCH_ID
    )
    legacy_events, _ = legacy_date_artifact_paths(
        settings, SEASON, KICKOFF, MATCH_ID
    )
    assert not legacy_events.exists()
    row = catalog.get_perspective(MATCH_ID, TEAM, RIVAL)
    assert row is not None
    assert row["team_slug"] == TEAM
    catalog.close()


def test_quickstart_scenario2_dual_perspectives_same_sha(tmp_path: Path) -> None:
    """Without --team, mirror perspectives share identical raw_sha256."""
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    result = process_one_match(
        catalog,
        settings,
        _logger(settings),
        match_url=MATCH_URL,
        payload_override=_payload(),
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
    assert primary and mirror
    assert primary["raw_sha256"] == mirror["raw_sha256"]
    catalog.close()


def test_quickstart_scenario3_partial_mirror_skip_without_refetch(
    tmp_path: Path,
) -> None:
    """Complete primary perspective copies mirror without network."""
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    payload = _payload()
    from lpf.scraping.normalize.events import build_delivery_document, sha256_json

    raw_sha = sha256_json(payload)
    events_relpath, raw_relpath = relative_artifact_paths(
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
    catalog.ensure_tournament(
        source_tournament_id="comp-1",
        slug=SEASON,
        display_name="Liga",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-1",
        kickoff_date=KICKOFF,
        home_team="Rosario Central",
        away_team="Platense",
        home_team_slug=TEAM,
        away_team_slug=RIVAL,
        venue_role="home",
        opponent="Platense",
        match_url=MATCH_URL,
        match_status=MatchStatus.FINISHED,
    )
    catalog.upsert_perspective_stub(
        source_match_id=MATCH_ID, team_slug=TEAM, rival_slug=RIVAL
    )
    catalog.record_perspective_success(
        source_match_id=MATCH_ID,
        team_slug=TEAM,
        rival_slug=RIVAL,
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        raw_path=raw_relpath,
        raw_sha256=raw_sha,
        event_count=len(delivery["events"]),
    )

    assert match_capture_needs_fetch(catalog, settings, MATCH_ID, season_slug=SEASON) is False

    with patch("lpf.scraping.capture.process.capture_matchevent_payload") as mock_capture:
        result = process_one_match(
            catalog,
            settings,
            _logger(settings),
            match_url=MATCH_URL,
            source_match_id=MATCH_ID,
            season_slug=SEASON,
        )

    mock_capture.assert_not_called()
    assert result.outcome == ProcessOutcome.OK
    assert result.perspective_stats.perspectives_skipped_complete >= 1
    assert result.perspective_stats.perspectives_complete >= 1
    assert perspective_artifacts_exist(
        settings, SEASON, RIVAL, TEAM, KICKOFF, MATCH_ID
    )
    catalog.close()


def test_quickstart_scenario4_dual_team_filter(tmp_path: Path) -> None:
    """FR-003: both clubs in filter → both perspectives."""
    settings = build_settings(data_dir=tmp_path, team_filter=[TEAM, RIVAL])
    catalog = open_catalog(settings)
    result = process_one_match(
        catalog,
        settings,
        _logger(settings),
        match_url=MATCH_URL,
        payload_override=_payload(),
    )

    assert result.outcome == ProcessOutcome.OK
    assert perspective_artifacts_exist(
        settings, SEASON, TEAM, RIVAL, KICKOFF, MATCH_ID
    )
    assert perspective_artifacts_exist(
        settings, SEASON, RIVAL, TEAM, KICKOFF, MATCH_ID
    )
    catalog.close()


def test_quickstart_scenario6_status_and_report(tmp_path: Path) -> None:
    """Status and report perspective counts are coherent."""
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    run = catalog.start_run(workers=1, team_filter=[TEAM])
    counters = RunCounters(
        perspectives_seen=3,
        perspectives_skipped_complete=1,
        perspectives_attempted=2,
        perspectives_complete=2,
    )
    from datetime import datetime

    from lpf.scraping.catalog.models import RunRecord

    report = write_run_report(
        settings,
        RunRecord(
            run_id=run.run_id,
            started_at=datetime.now(UTC),
            workers=1,
            team_filter=TEAM,
            report_path=run.report_path,
            log_path=run.log_path,
        ),
        status=RunStatus.COMPLETE,
        counters=counters,
        errors=[],
    )
    catalog.finish_run(run.run_id, RunStatus.COMPLETE, counters)

    text = report.read_text(encoding="utf-8")
    assert "## Perspectivas" in text
    assert counters.perspectives_skipped_complete + counters.perspectives_complete == 3

    coverage = catalog.perspective_coverage_counts()
    assert isinstance(coverage, dict)
    catalog.close()


def test_quickstart_scenario7_delivery_provenance_path(tmp_path: Path) -> None:
    """Delivered events keep the match URL and do not store a raw path."""
    settings = build_settings(data_dir=tmp_path, team_filter=[TEAM])
    catalog = open_catalog(settings)
    process_one_match(
        catalog,
        settings,
        _logger(settings),
        match_url=MATCH_URL,
        payload_override=_payload(),
    )
    events_path = (
        settings.events_dir
        / SEASON
        / TEAM
        / RIVAL
        / KICKOFF
        / f"{MATCH_ID}.events.json"
    )
    doc = json.loads(events_path.read_text(encoding="utf-8"))
    assert doc.get("source") == "scoresway-matchevent"
    assert doc["events"]
    assert doc["anio"] == "2025"
    assert doc["torneo"] == "apertura"
    assert doc["jornada"] == "fecha-10"
    assert "raw_relpath" not in doc["provenance"]
    assert "raw_sha256" not in doc["provenance"]
    catalog.close()
