"""T021 — CLI exit codes and worker-independent birthday index."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.cli.app import main
from lpf.core.paths import players_file
from lpf.scraping.capture.birthdays import (
    BirthdaysRunResult,
    BirthdaysYearResult,
    ClubRef,
    process_birthdays_year,
)
from lpf.scraping.capture.player_stats import SeasonOption
from lpf.scraping.store.players_layout import (
    extract_birthday_index,
    parse_squads_payload,
    persist_squads_year,
)

_PLANTEL = {
    "squad": [
        {
            "contestantId": "club-a",
            "person": [
                {"id": "p1", "matchName": "A. One", "lastName": "One", "type": "player"},
                {"id": "p2", "matchName": "B. Two", "lastName": "Two", "type": "player"},
            ],
        },
        {
            "contestantId": "club-b",
            "person": [
                {"id": "p1", "matchName": "A. One", "lastName": "One", "type": "player"},
                {"id": "p3", "matchName": "C. Three", "lastName": "Three", "type": "player"},
            ],
        },
    ]
}
_CLUB_A = {
    "squad": [
        {
            "contestantId": "club-a",
            "tournamentCalendarStartDate": "2025-01-23Z",
            "person": [{"id": "p1", "type": "player", "dateOfBirth": "2000-01-02"}],
        }
    ]
}
_CLUB_B = {
    "squad": [
        {
            "contestantId": "club-b",
            "tournamentCalendarStartDate": "2025-01-23Z",
            "person": [
                {"id": "p1", "type": "player", "dateOfBirth": "2000-01-02"},
                {"id": "p3", "type": "player", "dateOfBirth": "1998-05-05"},
            ],
        }
    ]
}
_REFS = [
    ClubRef("club-b", "club-b", "https://example.test/teams/club-b/club-b"),
    ClubRef("club-a", "club-a", "https://example.test/teams/club-a/club-a"),
]
_OPTION = SeasonOption(year=2025, label="2025", value="x")


def _fetch(ref: ClubRef) -> dict | None:
    if ref.contestant_id == "club-a":
        return _CLUB_A
    if ref.contestant_id == "club-b":
        return _CLUB_B
    return None


def test_birthdays_torneo_without_year_exits_2(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(tmp_path / "data"),
                "scrape",
                "birthdays",
                "--torneo",
                "not-a-year",
            ]
        )
    assert excinfo.value.code == 2


def test_partial_birthdays_fail_exits_0(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    persist_squads_year(data, 2025, _PLANTEL)
    before = players_file(data, 2025).read_bytes()

    def fake_ingest(data_root: Path, rules: object, **kwargs: object) -> BirthdaysRunResult:
        persist_squads_year(data_root, 2026, _PLANTEL)
        return BirthdaysRunResult(
            years_written=[2026],
            years_failed=[2025],
            files=[str(players_file(data_root, 2026))],
            clubs_ok=1,
            clubs_failed=0,
            with_dob=2,
            without_dob=1,
            year_results=[
                BirthdaysYearResult(year=2026, status="written", with_dob=2, without_dob=1),
                BirthdaysYearResult(year=2025, status="failed", error="no usable dateOfBirth"),
            ],
        )

    monkeypatch.setattr(
        "lpf.scraping.capture.birthdays.run_birthdays_ingest",
        fake_ingest,
    )
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "birthdays"])
    assert excinfo.value.code == 0
    assert players_file(data, 2025).read_bytes() == before
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "scrape birthdays"
    assert payload["result"]["years_written"] == [2026]
    assert payload["result"]["years_failed"] == [2025]
    assert payload["result"]["run_status"] == "incomplete"
    assert payload["result"]["with_dob"] == 2
    assert payload["result"]["without_dob"] == 1
    assert Path(payload["result"]["report_path"]).is_file()


def test_birthdays_browser_error_exits_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lpf.scraping.discover.browser import DiscoveryBrowserError

    def boom(*args: object, **kwargs: object) -> None:
        raise DiscoveryBrowserError("no browser")

    monkeypatch.setattr("lpf.scraping.capture.birthdays.run_birthdays_ingest", boom)
    with pytest.raises(SystemExit) as excinfo:
        main(["--data-dir", str(tmp_path / "data"), "scrape", "birthdays"])
    assert excinfo.value.code == 3


def test_birthdays_capture_error_exits_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lpf.scraping.capture.player_stats import BirthdaysCaptureError

    def boom(*args: object, **kwargs: object) -> None:
        raise BirthdaysCaptureError("no teams tab")

    monkeypatch.setattr("lpf.scraping.capture.birthdays.run_birthdays_ingest", boom)
    with pytest.raises(SystemExit) as excinfo:
        main(["--data-dir", str(tmp_path / "data"), "scrape", "birthdays"])
    assert excinfo.value.code == 3


def test_birthdays_zero_success_exits_1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        "lpf.scraping.capture.birthdays.run_birthdays_ingest",
        lambda *args, **kwargs: BirthdaysRunResult(years_failed=[2026]),
    )
    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "birthdays"])
    assert excinfo.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["run_status"] == "failed"
    assert Path(payload["result"]["report_path"]).is_file()


def test_birthdays_abort_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def abort(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("lpf.scraping.capture.birthdays.run_birthdays_ingest", abort)
    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "birthdays"])
    assert excinfo.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["run_status"] == "aborted"


def test_same_index_with_one_or_four_workers(tmp_path: Path) -> None:
    persist_squads_year(tmp_path, 2025, _PLANTEL)
    indexes: list[dict[str, str]] = []
    for workers in (1, 4):
        root = tmp_path / f"w{workers}"
        persist_squads_year(root, 2025, _PLANTEL)
        result = process_birthdays_year(
            root, _OPTION, _REFS, _fetch, workers=workers, delay=0.0
        )
        assert result.status == "written"
        payload = parse_squads_payload(players_file(root, 2025).read_text(encoding="utf-8"))
        indexes.append(extract_birthday_index(payload))
    assert indexes[0] == indexes[1]
    assert indexes[0]["p1"] == "2000-01-02"
    assert "p2" not in indexes[0]
    assert indexes[0]["p3"] == "1998-05-05"
