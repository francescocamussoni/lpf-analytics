"""T015 — coverage counts, gaps, no overwrite, missing plantel."""

from __future__ import annotations

from pathlib import Path

from lpf.core.paths import players_file
from lpf.scraping.capture.birthdays import (
    ClubRef,
    capture_birthdays_from_page,
    process_birthdays_year,
)
from lpf.scraping.capture.player_stats import SeasonOption
from lpf.scraping.store.players_layout import (
    apply_birthdays,
    coverage_counts,
    persist_birthdays_year,
    persist_squads_year,
)

_OPTION = SeasonOption(year=2025, label="2025", value="2025")
_CLUB = ClubRef(
    contestant_id="club-z",
    club_slug="zeta",
    href="https://example.test/teams/zeta/club-z",
)


def _ten_player_plantel() -> dict:
    people = [{"id": f"p{i:02d}", "type": "player", "matchName": f"P.{i}"} for i in range(10)]
    return {"squad": [{"contestantId": "club-z", "person": people}]}


def test_coverage_unique_ids_leave_gaps_without_key() -> None:
    dates = {f"p{i:02d}": "1995-01-01" for i in range(8)}
    enriched = apply_birthdays(_ten_player_plantel(), dates)
    counts = coverage_counts(enriched)
    assert counts.player_ids == 10
    assert counts.with_dob == 8
    assert counts.without_dob == 2
    assert counts.with_dob + counts.without_dob == 10
    missing = [
        person
        for person in enriched["squad"][0]["person"]
        if person["id"] in {"p08", "p09"}
    ]
    assert all("dateOfBirth" not in person for person in missing)


def test_zero_dates_does_not_overwrite(tmp_path: Path) -> None:
    persist_squads_year(tmp_path, 2025, _ten_player_plantel())
    before = players_file(tmp_path, 2025).read_bytes()
    status = persist_birthdays_year(tmp_path, 2025, _ten_player_plantel(), {})
    assert status == "failed"
    assert players_file(tmp_path, 2025).read_bytes() == before


def test_missing_plantel_does_not_create_file(tmp_path: Path) -> None:
    status = persist_birthdays_year(tmp_path, 2025, _ten_player_plantel(), {"p00": "1990-01-01"})
    assert status == "failed"
    assert not players_file(tmp_path, 2025).exists()


def test_no_plantel_does_not_open_teams(tmp_path: Path) -> None:
    fetch_calls: list[str] = []
    listed: list[int] = []

    def clubs_for_year(option: SeasonOption) -> list[ClubRef]:
        listed.append(option.year)
        raise AssertionError("must not list clubs without plantel")

    def fetch(ref: ClubRef) -> dict | None:
        fetch_calls.append(ref.contestant_id)
        return None

    result = capture_birthdays_from_page(
        object(),
        tmp_path,
        [_OPTION],
        delay=0.0,
        fetch_club=fetch,
        clubs_for_year=clubs_for_year,
    )
    assert result.years_failed == [2025]
    assert result.years_written == []
    assert listed == []
    assert fetch_calls == []
    assert not players_file(tmp_path, 2025).exists()


def test_process_year_without_plantel_skips_fetch(tmp_path: Path) -> None:
    calls: list[str] = []

    def fetch(ref: ClubRef) -> dict | None:
        calls.append(ref.contestant_id)
        return {"squad": [{"person": [{"id": "p00", "dateOfBirth": "1990-01-01"}]}]}

    year_result = process_birthdays_year(
        tmp_path, _OPTION, [_CLUB], fetch, workers=1, delay=0.0
    )
    assert year_result.status == "failed"
    assert year_result.error == "no plantel"
    assert calls == []
