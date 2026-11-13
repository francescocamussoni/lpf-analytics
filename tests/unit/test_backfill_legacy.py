"""Unit tests for legacy match_perspectives backfill."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.scraping.catalog.db import open_catalog
from lpf.scraping.domain.stage import MatchPlacement
from lpf.scraping.catalog.models import Coverage, MatchStatus
from lpf.scraping.settings import build_settings
from lpf.scraping.store.json_layout import write_match_artifacts

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
MATCH_ID = "4z5dp6mexzfv93ifk6viw7z84"
SEASON = "liga-test-2025"
KICKOFF = "2025-03-10"
_PLACEMENT = MatchPlacement("2025", "apertura", "fecha-10")


def test_backfill_legacy_match_perspectives_from_date_path(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    from lpf.scraping.normalize.events import build_delivery_document, sha256_json
    from lpf.scraping.store.json_layout import legacy_date_relative_artifact_paths

    raw_sha = sha256_json(payload)
    events_relpath, raw_relpath = legacy_date_relative_artifact_paths(
        settings, SEASON, KICKOFF, MATCH_ID
    )
    delivery = build_delivery_document(
        payload,
        match_url="https://example.com/match",
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    write_match_artifacts(
        settings,
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        raw_payload=payload,
        delivery_document=delivery,
    )

    catalog.ensure_tournament(
        source_tournament_id="comp-1",
        slug=SEASON,
        display_name="Liga Test",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-1",
        kickoff_date=KICKOFF,
        home_team="Rosario Central",
        away_team="Platense",
        home_team_slug="rosario-central",
        away_team_slug="platense",
        venue_role="home",
        opponent="Platense",
        match_url="https://example.com/match",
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

    assert catalog.get_perspective(MATCH_ID, "rosario-central", "platense") is None
    backfilled = catalog.backfill_legacy_match_perspectives()
    assert backfilled == 1

    row = catalog.get_perspective(MATCH_ID, "rosario-central", "platense")
    assert row is not None
    assert row["coverage"] == Coverage.COMPLETE.value
    assert row["events_path"] == events_relpath
    catalog.close()


def test_backfill_skips_non_legacy_paths(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    events_relpath = f"events/{SEASON}/rosario-central/platense/{MATCH_ID}.events.json"
    raw_relpath = f"raw/{SEASON}/rosario-central/platense/{MATCH_ID}.matchevent.json"
    (settings.data_dir / events_relpath).parent.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / raw_relpath).parent.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / events_relpath).write_text("{}", encoding="utf-8")
    (settings.data_dir / raw_relpath).write_text("{}", encoding="utf-8")

    catalog.ensure_tournament(
        source_tournament_id="comp-1",
        slug=SEASON,
        display_name="Liga Test",
        label_family="liga_profesional",
    )
    catalog.upsert_match_stub(
        source_match_id=MATCH_ID,
        source_tournament_id="comp-1",
        kickoff_date=KICKOFF,
        home_team="Rosario Central",
        away_team="Platense",
        home_team_slug="rosario-central",
        away_team_slug="platense",
        venue_role="home",
        opponent="Platense",
        match_url="https://example.com/match",
        match_status=MatchStatus.FINISHED,
    )
    catalog.record_capture_success(
        source_match_id=MATCH_ID,
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        raw_path=raw_relpath,
        raw_sha256="abc",
        event_count=1,
    )

    assert catalog.backfill_legacy_match_perspectives() == 0
    catalog.close()


def test_reconcile_runs_backfill(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    from lpf.scraping.normalize.events import build_delivery_document, sha256_json
    from lpf.scraping.store.json_layout import legacy_date_relative_artifact_paths

    raw_sha = sha256_json(payload)
    _events_relpath, raw_relpath = legacy_date_relative_artifact_paths(
        settings, SEASON, KICKOFF, MATCH_ID
    )
    delivery = build_delivery_document(
        payload,
        match_url="https://example.com/match",
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        placement=_PLACEMENT,
        stage_name="1st Phase",
        week="10",
    )
    write_match_artifacts(
        settings,
        season_slug=SEASON,
        kickoff_date=KICKOFF,
        source_match_id=MATCH_ID,
        raw_payload=payload,
        delivery_document=delivery,
    )

    stats = catalog.reconcile_filesystem()
    assert stats.imported_from_disk == 1
    assert stats.backfilled_perspectives == 1
    assert catalog.get_perspective(MATCH_ID, "rosario-central", "platense") is not None
    catalog.close()
