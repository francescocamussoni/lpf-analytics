"""Unit tests for process_one_match with fixture payload override."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from lpf.scraping.capture.process import (
    ProcessOutcome,
    match_capture_needs_fetch,
    process_one_match,
)
from lpf.scraping.catalog.db import open_catalog
from lpf.scraping.catalog.models import Coverage, MatchStatus, RunStatus
from lpf.scraping.logutil import RunLogger
from lpf.scraping.settings import build_settings

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
MATCH_URL = (
    "https://www.scoresway.com/en_GB/soccer/argentina-liga-profesional/"
    "2025/rosario-central-v-platense/4z5dp6mexzfv93ifk6viw7z84/match-summary"
)
MATCH_ID = "4z5dp6mexzfv93ifk6viw7z84"
SEASON = "argentina-liga-profesional"
TEAM = "rosario-central"
RIVAL = "platense"


def _events_file(settings, team: str, rival: str) -> Path:
    return (
        settings.data_dir
        / "2025"
        / "events"
        / "apertura"
        / team
        / rival
        / "fecha-10"
        / f"{MATCH_ID}.events.json"
    )


def _run_with_fixture(
    tmp_path: Path,
    *,
    team_filter: list[str] | None = None,
    torneo_filter: str | None = None,
    payload: dict | None = None,
) -> tuple:
    settings = build_settings(data_dir=tmp_path, team_filter=team_filter)
    catalog = open_catalog(settings)
    run = catalog.start_run(workers=1)
    logger = RunLogger(settings, run.run_id, run.log_path or "logs/test.jsonl")
    if payload is None:
        payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    result = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
        torneo_filter=torneo_filter,
    )
    return settings, catalog, result


def test_process_one_match_skips_other_phase_without_classification_error(
    tmp_path: Path,
) -> None:
    settings, catalog, result = _run_with_fixture(
        tmp_path, team_filter=[TEAM], torneo_filter="clausura"
    )

    assert result.outcome == ProcessOutcome.SKIP
    assert "clasific" not in result.message.lower()
    assert not _events_file(settings, TEAM, RIVAL).is_file()
    assert list(settings.data_dir.rglob("*.events.json")) == []

    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["coverage"] != Coverage.COMPLETE.value
    assert row["placement_torneo"] == "apertura"
    same_phase = catalog.list_pending_finished(
        team_filter=[TEAM], torneo_filter="clausura"
    )
    assert MATCH_ID not in {item["source_match_id"] for item in same_phase}
    other_phase = catalog.list_pending_finished(
        team_filter=[TEAM], torneo_filter="apertura"
    )
    assert MATCH_ID in {item["source_match_id"] for item in other_phase}
    unfiltered = catalog.list_pending_finished(team_filter=[TEAM])
    assert MATCH_ID in {item["source_match_id"] for item in unfiltered}

    logger = RunLogger(settings, "phase-retry", "logs/test.jsonl")
    with patch(
        "lpf.scraping.capture.process.capture_matchevent_payload",
        side_effect=AssertionError("no debe bajar de nuevo"),
    ) as fetch:
        again = process_one_match(
            catalog,
            settings,
            logger,
            match_url=MATCH_URL,
            source_match_id=MATCH_ID,
            torneo_filter="clausura",
        )
    assert again.outcome == ProcessOutcome.SKIP
    fetch.assert_not_called()
    assert not _events_file(settings, TEAM, RIVAL).is_file()

    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    written = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
        torneo_filter="apertura",
        source_match_id=MATCH_ID,
    )
    assert written.outcome == ProcessOutcome.OK
    assert _events_file(settings, TEAM, RIVAL).is_file()
    catalog.close()


def test_process_one_match_writes_matching_phase(tmp_path: Path) -> None:
    settings, catalog, result = _run_with_fixture(
        tmp_path, team_filter=[TEAM], torneo_filter="apertura"
    )

    assert result.outcome == ProcessOutcome.OK
    assert _events_file(settings, TEAM, RIVAL).is_file()
    catalog.close()


def test_process_one_match_unknown_stage_stays_a_classification_error(
    tmp_path: Path,
) -> None:
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    payload["matchInfo"]["stage"]["name"] = "Grupo A"
    settings, catalog, result = _run_with_fixture(
        tmp_path,
        team_filter=[TEAM],
        torneo_filter="apertura",
        payload=payload,
    )

    assert result.outcome == ProcessOutcome.FAIL
    assert not _events_file(settings, TEAM, RIVAL).is_file()
    catalog.close()


def test_process_one_match_writes_perspective_artifacts_and_catalog(
    tmp_path: Path,
) -> None:
    settings, catalog, result = _run_with_fixture(
        tmp_path, team_filter=[TEAM]
    )

    assert result.outcome == ProcessOutcome.OK
    assert result.event_count == 3
    assert result.source_match_id == MATCH_ID

    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["coverage"] == Coverage.COMPLETE.value
    assert row["event_count"] == 3
    assert row["events_path"] == _events_file(settings, TEAM, RIVAL).relative_to(
        settings.data_dir
    ).as_posix()
    assert row["raw_path"] is None

    assert _events_file(settings, TEAM, RIVAL).is_file()
    assert list(settings.data_dir.rglob("*.matchevent.json")) == []
    perspective = catalog.get_perspective(MATCH_ID, TEAM, RIVAL)
    assert perspective is not None
    assert perspective["coverage"] == Coverage.COMPLETE.value
    catalog.close()


def test_process_one_match_writes_both_perspectives_when_both_teams_filtered(
    tmp_path: Path,
) -> None:
    settings, catalog, result = _run_with_fixture(
        tmp_path, team_filter=[TEAM, RIVAL]
    )

    assert result.outcome == ProcessOutcome.OK
    assert _events_file(settings, TEAM, RIVAL).is_file()
    assert _events_file(settings, RIVAL, TEAM).is_file()
    assert catalog.get_perspective(MATCH_ID, TEAM, RIVAL) is not None
    assert catalog.get_perspective(MATCH_ID, RIVAL, TEAM) is not None
    catalog.close()


def test_process_one_match_reuses_discover_tournament_id(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path, team_filter=[TEAM])
    catalog = open_catalog(settings)
    discover_tournament_id = "3l4bzc8syz1ea2dnv453kp89g"
    catalog.ensure_tournament(
        source_tournament_id=discover_tournament_id,
        slug=SEASON,
        display_name="Liga Profesional",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id=discover_tournament_id,
        kickoff_date="2025-03-10",
        home_team="Rosario Central",
        away_team="Platense",
        home_team_slug=TEAM,
        away_team_slug=RIVAL,
        venue_role="home",
        opponent="Platense",
        match_url=MATCH_URL,
        match_status=MatchStatus.FINISHED,
    )

    run = catalog.start_run(workers=1)
    logger = RunLogger(settings, run.run_id, run.log_path or "logs/test.jsonl")
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    result = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
    )

    assert result.outcome == ProcessOutcome.OK
    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["source_tournament_id"] == discover_tournament_id
    catalog.close()


def test_process_one_match_skips_when_complete(tmp_path: Path) -> None:
    settings, catalog, first = _run_with_fixture(tmp_path, team_filter=[TEAM])
    assert first.outcome == ProcessOutcome.OK

    run = catalog.start_run(workers=1)
    logger = RunLogger(settings, run.run_id, run.log_path or "logs/test2.jsonl")
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    second = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
    )

    assert second.outcome == ProcessOutcome.SKIP
    catalog.finish_run(run.run_id, RunStatus.COMPLETE)
    catalog.close()


def test_process_one_match_writes_catalog_official_scores(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path, team_filter=[TEAM])
    catalog = open_catalog(settings)
    run = catalog.start_run(workers=1)
    logger = RunLogger(settings, run.run_id, run.log_path or "logs/test.jsonl")
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    result = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
        score_home=2,
        score_away=1,
    )
    assert result.outcome == ProcessOutcome.OK
    delivery = json.loads(_events_file(settings, TEAM, RIVAL).read_text(encoding="utf-8"))
    assert delivery["score_home"] == 2
    assert delivery["score_away"] == 1
    catalog.close()


def test_empty_event_list_is_written_as_partial(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    logger = RunLogger(settings, "partial-run", "logs/test.jsonl")
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    payload["liveData"]["event"] = []

    result = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=payload,
    )

    assert result.outcome == ProcessOutcome.OK
    assert result.coverage == Coverage.PARTIAL
    for team, rival in ((TEAM, RIVAL), (RIVAL, TEAM)):
        events_path = _events_file(settings, team, rival)
        assert events_path.is_file()
        delivery = json.loads(events_path.read_text(encoding="utf-8"))
        assert delivery["coverage"] == "partial"
        assert delivery["events"] == []
        perspective = catalog.get_perspective(MATCH_ID, team, rival)
        assert perspective is not None
        assert perspective["coverage"] == Coverage.PARTIAL.value
    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["coverage"] == Coverage.PARTIAL.value

    with patch(
        "lpf.scraping.capture.process.capture_matchevent_payload",
        return_value=payload,
    ) as mock_capture:
        second = process_one_match(
            catalog,
            settings,
            logger,
            match_url=MATCH_URL,
            source_match_id=MATCH_ID,
            season_slug=SEASON,
        )

    mock_capture.assert_called_once()
    assert second.outcome == ProcessOutcome.OK
    assert second.coverage == Coverage.PARTIAL
    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["coverage"] == Coverage.PARTIAL.value
    for team, rival in ((TEAM, RIVAL), (RIVAL, TEAM)):
        delivery = json.loads(
            _events_file(settings, team, rival).read_text(encoding="utf-8")
        )
        assert delivery["coverage"] == "partial"
        perspective = catalog.get_perspective(MATCH_ID, team, rival)
        assert perspective is not None
        assert perspective["coverage"] == Coverage.PARTIAL.value
    catalog.close()


def test_complete_feed_replaces_partial_file(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    logger = RunLogger(settings, "partial-run", "logs/test.jsonl")
    full_payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    empty_payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    empty_payload["liveData"]["event"] = []

    first = process_one_match(
        catalog,
        settings,
        logger,
        match_url=MATCH_URL,
        payload_override=empty_payload,
    )
    assert first.outcome == ProcessOutcome.OK
    assert first.coverage == Coverage.PARTIAL

    with patch(
        "lpf.scraping.capture.process.capture_matchevent_payload",
        return_value=full_payload,
    ) as mock_capture:
        second = process_one_match(
            catalog,
            settings,
            logger,
            match_url=MATCH_URL,
            source_match_id=MATCH_ID,
            season_slug=SEASON,
        )

    mock_capture.assert_called_once()
    assert second.outcome == ProcessOutcome.OK
    assert second.coverage == Coverage.COMPLETE
    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["coverage"] == Coverage.COMPLETE.value
    for team, rival in ((TEAM, RIVAL), (RIVAL, TEAM)):
        delivery = json.loads(
            _events_file(settings, team, rival).read_text(encoding="utf-8")
        )
        assert delivery["coverage"] == "complete"
        assert delivery["events"]
        perspective = catalog.get_perspective(MATCH_ID, team, rival)
        assert perspective is not None
        assert perspective["coverage"] == Coverage.COMPLETE.value
    catalog.close()


def test_legacy_events_without_placement_still_fetches(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    logger = RunLogger(settings, "legacy-run", "logs/test.jsonl")
    legacy = (
        settings.events_dir
        / SEASON
        / TEAM
        / RIVAL
        / "2025-03-10"
        / f"{MATCH_ID}.events.json"
    )
    legacy.parent.mkdir(parents=True)
    legacy.write_text(
        json.dumps({"coverage": "complete", "events": []}),
        encoding="utf-8",
    )
    catalog.ensure_tournament(
        source_tournament_id="comp-lp-2025",
        slug=SEASON,
        display_name="Liga Profesional",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-lp-2025",
        kickoff_date="2025-03-10",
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
        source_match_id=MATCH_ID,
        team_slug=TEAM,
        rival_slug=RIVAL,
    )
    rel = legacy.relative_to(settings.data_dir).as_posix()
    catalog.record_perspective_success(
        source_match_id=MATCH_ID,
        team_slug=TEAM,
        rival_slug=RIVAL,
        coverage=Coverage.COMPLETE,
        events_path=rel,
        event_count=0,
    )

    assert match_capture_needs_fetch(catalog, settings, MATCH_ID, season_slug=SEASON)

    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    with patch(
        "lpf.scraping.capture.process.capture_matchevent_payload",
        return_value=payload,
    ) as mock_capture:
        result = process_one_match(
            catalog,
            settings,
            logger,
            match_url=MATCH_URL,
            source_match_id=MATCH_ID,
            season_slug=SEASON,
        )

    mock_capture.assert_called_once()
    assert result.outcome == ProcessOutcome.OK
    assert _events_file(settings, RIVAL, TEAM).is_file()
    catalog.close()
