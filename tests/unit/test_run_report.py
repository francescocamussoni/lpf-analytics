"""Unit tests for run report perspective counters."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from events_scrapper.catalog.db import open_catalog
from events_scrapper.catalog.models import RunCounters, RunRecord, RunStatus
from events_scrapper.config import build_settings
from events_scrapper.report.run_report import write_run_report


def test_write_run_report_includes_perspective_table(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    run_record = RunRecord(
        run_id="test-run",
        started_at=datetime(2025, 3, 10, tzinfo=timezone.utc),
        workers=1,
        season_filter="liga-test",
        team_filter="rosario-central",
        report_path="reports/test-run.md",
        log_path="logs/test-run.jsonl",
    )
    counters = RunCounters(
        matches_seen=10,
        perspectives_seen=4,
        perspectives_skipped_complete=1,
        perspectives_attempted=3,
        perspectives_complete=2,
        perspectives_partial=0,
        perspectives_missing=1,
    )

    report_path = write_run_report(
        settings,
        run_record,
        status=RunStatus.INCOMPLETE,
        counters=counters,
        errors=[("match1", "rosario-central", "platense", "timeout")],
        finished_at=datetime(2025, 3, 10, 1, 0, tzinfo=timezone.utc),
    )

    text = report_path.read_text(encoding="utf-8")
    assert "## Perspectivas" in text
    assert "| Vistas | 4 |" in text
    assert "| Saltadas (complete) | 1 |" in text
    assert "| Intentadas | 3 |" in text
    assert "| Completas | 2 |" in text
    assert "| Faltantes | 1 |" in text
    assert "--team**: rosario-central" in text
    assert "`match1` `rosario-central/platense`: timeout" in text


def test_finish_run_persists_perspective_counters(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    run = catalog.start_run(
        workers=1,
        season_filter="liga-test",
        team_filter=["rosario-central"],
    )
    counters = RunCounters(
        perspectives_seen=2,
        perspectives_skipped_complete=1,
        perspectives_attempted=1,
        perspectives_complete=1,
    )
    catalog.finish_run(run.run_id, RunStatus.COMPLETE, counters)
    last = catalog.get_last_run()
    assert last is not None
    assert last["perspectives_seen"] == 2
    assert last["perspectives_skipped_complete"] == 1
    assert last["perspectives_attempted"] == 1
    assert last["perspectives_complete"] == 1
    assert last["team_filter"] == "rosario-central"
    catalog.close()


def test_perspective_coverage_counts_with_team_filter(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path)
    catalog = open_catalog(settings)
    catalog.ensure_tournament(
        source_tournament_id="t1",
        slug="liga-test",
        display_name="Liga Test",
        label_family="liga_profesional",
    )
    from events_scrapper.catalog.models import Coverage, MatchStatus

    catalog.upsert_match_stub(
        source_match_id="m1",
        source_tournament_id="t1",
        kickoff_date="2025-03-10",
        home_team="Rosario Central",
        away_team="Platense",
        home_team_slug="rosario-central",
        away_team_slug="platense",
        venue_role="home",
        opponent="Platense",
        match_url="https://example.com/m1",
        match_status=MatchStatus.FINISHED,
    )
    events_relpath = "events/liga-test/rosario-central/platense/m1.events.json"
    raw_relpath = "raw/liga-test/rosario-central/platense/m1.matchevent.json"
    (settings.data_dir / events_relpath).parent.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / raw_relpath).parent.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / events_relpath).write_text("{}", encoding="utf-8")
    (settings.data_dir / raw_relpath).write_text("{}", encoding="utf-8")
    catalog.upsert_perspective_stub(
        source_match_id="m1",
        team_slug="rosario-central",
        rival_slug="platense",
    )
    catalog.record_perspective_success(
        source_match_id="m1",
        team_slug="rosario-central",
        rival_slug="platense",
        coverage=Coverage.COMPLETE,
        events_path=events_relpath,
        raw_path=raw_relpath,
        raw_sha256="abc",
        event_count=3,
    )
    catalog.upsert_perspective_stub(
        source_match_id="m1",
        team_slug="platense",
        rival_slug="rosario-central",
    )
    catalog.record_perspective_failure(
        source_match_id="m1",
        team_slug="platense",
        rival_slug="rosario-central",
        coverage=Coverage.MISSING,
        coverage_reason="pending",
        last_error="pending",
    )

    all_counts = catalog.perspective_coverage_counts()
    assert all_counts["complete"] == 1
    assert all_counts["missing"] == 1

    rc_counts = catalog.perspective_coverage_counts(team_filter=["rosario-central"])
    assert rc_counts == {"complete": 1}

    by_team = catalog.perspective_summary_for_team("rosario-central")
    assert by_team == {"complete": 1}
    catalog.close()
