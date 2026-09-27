"""Unit tests for support ingest markdown reports (T025)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from lpf.scraping.report.support_report import write_support_report


def test_squads_support_report_lists_years_and_status(tmp_path: Path) -> None:
    path = write_support_report(
        tmp_path,
        kind="squads",
        run_id="squads-test",
        run_status="incomplete",
        torneo="2026",
        delay=2.0,
        started_at=datetime(2026, 9, 13, tzinfo=UTC),
        finished_at=datetime(2026, 9, 13, 1, tzinfo=UTC),
        counts={
            "years_written": [2026],
            "years_failed": [2025],
            "squad_count": 1,
            "person_count": 2,
        },
        errors=["FAIL squads 2025: feed missing"],
    )
    text = path.read_text(encoding="utf-8")
    assert path == tmp_path / "reports" / "squads-test.md"
    assert "dimensión de apoyo" in text
    assert "`incomplete`" in text
    assert "| years_written | 2026 |" in text
    assert "| years_failed | 2025 |" in text
    assert "--torneo**: 2026" in text
    assert "event-by-event" in text
    assert "FAIL squads 2025" in text


def test_birthdays_support_report_lists_coverage(tmp_path: Path) -> None:
    path = write_support_report(
        tmp_path,
        kind="birthdays",
        run_id="birthdays-test",
        run_status="complete",
        torneo="2025",
        delay=2.0,
        started_at=datetime(2026, 9, 25, tzinfo=UTC),
        finished_at=datetime(2026, 9, 25, 1, tzinfo=UTC),
        counts={
            "years_written": [2025],
            "years_failed": [],
            "with_dob": 8,
            "without_dob": 2,
            "clubs_failed": 1,
        },
    )
    text = path.read_text(encoding="utf-8")
    assert "Fechas de nacimiento" in text
    assert "| with_dob | 8 |" in text
    assert "| without_dob | 2 |" in text
    assert "dateOfBirth" in text
    assert "event-by-event" in text


def test_crests_support_report_lists_crest_counters(tmp_path: Path) -> None:
    path = write_support_report(
        tmp_path,
        kind="crests",
        run_id="crests-test",
        run_status="complete",
        torneo=None,
        delay=1.0,
        started_at=datetime(2026, 9, 13, tzinfo=UTC),
        finished_at=datetime(2026, 9, 13, 1, tzinfo=UTC),
        counts={"written": 2, "skipped": 1, "failed": 0, "missing": 0},
    )
    text = path.read_text(encoding="utf-8")
    assert "| written | 2 |" in text
    assert "(todas las Season del desplegable)" in text
    assert "No escribe `events/`." in text
