"""T024 — CLI exit codes for scrape squads / crests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.cli.app import main
from lpf.core.paths import players_file
from lpf.scraping.capture.squads import SquadsRunResult
from lpf.scraping.store.players_layout import persist_squads_year

_PRIOR = {
    "squad": [
        {
            "contestantId": "old-club",
            "contestantName": "Old Club",
            "person": [{"id": "p0", "matchName": "Z. Zero", "lastName": "Zero"}],
        }
    ]
}
_NEW = {
    "squad": [
        {
            "contestantId": "new-club",
            "contestantName": "New Club",
            "person": [{"id": "p1", "matchName": "A. One", "lastName": "One"}],
        }
    ]
}


def test_squads_torneo_without_year_exits_2(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(tmp_path / "data"),
                "scrape",
                "squads",
                "--torneo",
                "not-a-year",
            ]
        )
    assert excinfo.value.code == 2


def test_crests_torneo_without_year_exits_2(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(tmp_path / "data"),
                "scrape",
                "crests",
                "--torneo",
                "not-a-year",
            ]
        )
    assert excinfo.value.code == 2


def test_partial_squads_fail_exits_0_and_keeps_prior_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    persist_squads_year(data, 2025, _PRIOR)
    before = players_file(data, 2025).read_bytes()

    def fake_ingest(data_root: Path, rules: object, **kwargs: object) -> SquadsRunResult:
        persist_squads_year(data_root, 2026, _NEW)
        return SquadsRunResult(
            years_written=[2026],
            years_failed=[2025],
            files=[str(players_file(data_root, 2026))],
            squad_count=1,
            person_count=1,
        )

    monkeypatch.setattr(
        "lpf.scraping.capture.squads.run_squads_ingest",
        fake_ingest,
    )
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "squads"])
    assert excinfo.value.code == 0
    assert players_file(data, 2025).read_bytes() == before
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "scrape squads"
    assert payload["result"]["years_written"] == [2026]
    assert payload["result"]["years_failed"] == [2025]
    assert payload["result"]["run_status"] == "incomplete"
    report = Path(payload["result"]["report_path"])
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert "incomplete" in text
    assert "2026" in text


def test_squads_browser_error_exits_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lpf.scraping.discover.browser import DiscoveryBrowserError

    def boom(*args: object, **kwargs: object) -> None:
        raise DiscoveryBrowserError("no browser")

    monkeypatch.setattr("lpf.scraping.capture.squads.run_squads_ingest", boom)
    with pytest.raises(SystemExit) as excinfo:
        main(["--data-dir", str(tmp_path / "data"), "scrape", "squads"])
    assert excinfo.value.code == 3


def test_squads_zero_success_exits_1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        "lpf.scraping.capture.squads.run_squads_ingest",
        lambda *args, **kwargs: SquadsRunResult(years_failed=[2026]),
    )
    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "squads"])
    assert excinfo.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["run_status"] == "failed"
    assert Path(payload["result"]["report_path"]).is_file()


def test_squads_abort_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def abort(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("lpf.scraping.capture.squads.run_squads_ingest", abort)
    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "squads"])
    assert excinfo.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["run_status"] == "aborted"


def test_crests_skip_only_exits_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from lpf.scraping.capture.crests import CrestsRunResult

    monkeypatch.setattr(
        "lpf.scraping.capture.crests.run_crests_ingest",
        lambda *args, **kwargs: CrestsRunResult(skipped=3, years_visited=[2026]),
    )
    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "crests"])
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "scrape crests"
    assert payload["result"]["skipped"] == 3
    assert payload["result"]["run_status"] == "complete"
    assert Path(payload["result"]["report_path"]).is_file()
