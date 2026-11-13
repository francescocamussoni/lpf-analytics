"""Unit tests for catalog skip behavior (complete + files → no recapture)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from lpf.scraping.capture.process import ProcessOutcome, is_match_fully_skippable, process_one_match
from lpf.scraping.catalog.db import open_catalog, settings_relative
from lpf.scraping.catalog.models import Coverage, MatchStatus
from lpf.scraping.domain.stage import MatchPlacement
from lpf.scraping.logutil import RunLogger
from lpf.scraping.settings import build_settings
from lpf.scraping.store.json_layout import (
    legacy_date_relative_artifact_paths,
    write_match_artifacts,
    write_perspective_events,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
MATCH_ID = "4z5dp6mexzfv93ifk6viw7z84"
MATCH_URL = (
    "https://www.scoresway.com/en_GB/soccer/argentina-liga-profesional/"
    "2025/rosario-central-v-platense/4z5dp6mexzfv93ifk6viw7z84/match-summary"
)
SEASON = "liga-test-2025"
TEAM = "rosario-central"
RIVAL = "platense"
_PLACEMENT = MatchPlacement("2025", "apertura", "fecha-10")


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def settings(data_dir: Path):
    return build_settings(data_dir=data_dir, team_filter=[TEAM])


@pytest.fixture
def catalog(settings):
    cat = open_catalog(settings)
    yield cat
    cat.close()


@pytest.fixture
def logger(settings):
    return RunLogger(settings, "test-run", "logs/test.jsonl")


def _seed_complete_perspective(catalog, settings, payload: dict) -> None:
    from lpf.scraping.normalize.events import build_delivery_document

    kickoff = "2025-03-10"
    delivery = build_delivery_document(
        payload,
        match_url=MATCH_URL,
        season_slug=SEASON,
        kickoff_date=kickoff,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    delivery["storage_perspective"] = {"team_slug": TEAM, "rival_slug": RIVAL}
    events_path = write_perspective_events(
        settings,
        anio=_PLACEMENT.anio,
        torneo=_PLACEMENT.torneo,
        team_slug=TEAM,
        rival_slug=RIVAL,
        jornada=_PLACEMENT.jornada,
        source_match_id=MATCH_ID,
        delivery_document=delivery,
    )
    events_relpath = settings_relative(settings, events_path).as_posix()
    catalog.ensure_tournament(
        source_tournament_id="comp-lp-2025",
        slug=SEASON,
        display_name="Liga Test 2025",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-lp-2025",
        kickoff_date=kickoff,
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
    catalog.record_perspective_success(
        source_match_id=MATCH_ID,
        team_slug=TEAM,
        rival_slug=RIVAL,
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        event_count=len(delivery["events"]),
    )
    catalog.record_capture_success(
        source_match_id=MATCH_ID,
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        event_count=len(delivery["events"]),
    )


def test_is_match_fully_skippable_when_perspective_complete(catalog, settings) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    _seed_complete_perspective(catalog, settings, payload)

    assert is_match_fully_skippable(catalog, MATCH_ID, team_filter=[TEAM]) is True
    assert catalog.list_pending_finished(team_filter=[TEAM]) == []


def test_not_skippable_when_perspective_row_missing_files(catalog, settings) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    _seed_complete_perspective(catalog, settings, payload)

    events_path = (
        settings.events_dir
        / "2025"
        / "apertura"
        / TEAM
        / RIVAL
        / "fecha-10"
        / f"{MATCH_ID}.events.json"
    )
    events_path.unlink()

    assert is_match_fully_skippable(catalog, MATCH_ID, team_filter=[TEAM]) is False
    pending = catalog.list_pending_finished(team_filter=[TEAM])
    assert len(pending) == 1
    assert pending[0]["source_match_id"] == MATCH_ID


def test_process_one_match_skips_without_capture(catalog, settings, logger) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    _seed_complete_perspective(catalog, settings, payload)

    with patch("lpf.scraping.capture.process.capture_matchevent_payload") as mock_capture:
        result = process_one_match(
            catalog,
            settings,
            logger,
            match_url=MATCH_URL,
            season_slug=SEASON,
            kickoff_date="2025-03-10",
            source_match_id=MATCH_ID,
        )

    mock_capture.assert_not_called()
    assert result.outcome == ProcessOutcome.SKIP
    assert result.coverage == Coverage.COMPLETE


def test_reconcile_imports_orphan_legacy_files(catalog, settings) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    from lpf.scraping.normalize.events import build_delivery_document, sha256_json

    kickoff = "2025-03-10"
    raw_sha = sha256_json(payload)
    _events_relpath, raw_relpath = legacy_date_relative_artifact_paths(
        settings, SEASON, kickoff, MATCH_ID
    )
    delivery = build_delivery_document(
        payload,
        match_url=MATCH_URL,
        season_slug=SEASON,
        kickoff_date=kickoff,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    write_match_artifacts(
        settings,
        season_slug=SEASON,
        kickoff_date=kickoff,
        source_match_id=MATCH_ID,
        raw_payload=payload,
        delivery_document=delivery,
    )

    stats = catalog.reconcile_filesystem()
    assert stats.imported_from_disk == 1
    row = catalog.get_match(MATCH_ID)
    assert row is not None
    assert row["coverage"] == Coverage.COMPLETE.value
    assert catalog.is_skippable(MATCH_ID) is True


def test_reconcile_opens_gap_when_legacy_files_missing(catalog, settings) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    from lpf.scraping.normalize.events import build_delivery_document, sha256_json

    kickoff = "2025-03-10"
    raw_sha = sha256_json(payload)
    events_relpath, raw_relpath = legacy_date_relative_artifact_paths(
        settings, SEASON, kickoff, MATCH_ID
    )
    delivery = build_delivery_document(
        payload,
        match_url=MATCH_URL,
        season_slug=SEASON,
        kickoff_date=kickoff,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    write_match_artifacts(
        settings,
        season_slug=SEASON,
        kickoff_date=kickoff,
        source_match_id=MATCH_ID,
        raw_payload=payload,
        delivery_document=delivery,
    )
    catalog.ensure_tournament(
        source_tournament_id="comp-lp-2025",
        slug=SEASON,
        display_name="Liga Test 2025",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-lp-2025",
        kickoff_date=kickoff,
        home_team="Rosario Central",
        away_team="Platense",
        venue_role="home",
        opponent="Platense",
        match_url=MATCH_URL,
        match_status=MatchStatus.FINISHED,
    )
    catalog.record_capture_success(
        source_match_id=MATCH_ID,
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        raw_path=raw_relpath,
        raw_sha256=raw_sha,
        event_count=len(delivery["events"]),
    )

    events_path = settings.events_dir / SEASON / kickoff / f"{MATCH_ID}.events.json"
    raw_path = settings.raw_dir / SEASON / kickoff / f"{MATCH_ID}.matchevent.json"
    events_path.unlink()
    raw_path.unlink()

    stats = catalog.reconcile_filesystem()
    assert stats.gaps_opened == 1
    row = catalog.get_match(MATCH_ID)
    assert row["coverage"] == Coverage.MISSING.value


def test_complete_when_events_file_exists_without_raw(catalog, settings):
    events = settings.events_dir / "2025/apertura/rosario-central/platense/fecha-14/abc.events.json"
    events.parent.mkdir(parents=True)
    events.write_text("{}", encoding="utf-8")
    rel = events.relative_to(settings.data_dir).as_posix()
    catalog.record_perspective_success(
        source_match_id="abc",
        team_slug="rosario-central",
        rival_slug="platense",
        coverage=Coverage.COMPLETE,
        events_path=rel,
        event_count=1,
    )
    assert catalog.is_perspective_skippable("abc", "rosario-central", "platense")


def test_catalog_thread_safe_from_worker_pool(catalog) -> None:
    """Catalog must be usable from ThreadPoolExecutor workers (US3)."""
    from concurrent.futures import ThreadPoolExecutor

    def read_count() -> int:
        return catalog.match_count()

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(lambda _: read_count(), range(8)))
    assert all(c == counts[0] for c in counts)
