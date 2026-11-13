"""Unit tests for process_one_match with fixture payload override."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.scraping.capture.process import ProcessOutcome, process_one_match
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
        settings.events_dir
        / "2025"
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
) -> tuple:
    settings = build_settings(data_dir=tmp_path, team_filter=team_filter)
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
    )
    return settings, catalog, result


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
