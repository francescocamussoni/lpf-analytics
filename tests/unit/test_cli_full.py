"""Unit tests for ``lpf scrape full`` orchestration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.cli.app import main
from lpf.cli.scraping import StepOutcome


def _ok(name: str) -> StepOutcome:
    return StepOutcome(exit_code=0, result={"step": name}, envelope_status="ok")


def _fail(name: str, code: int) -> StepOutcome:
    return StepOutcome(
        exit_code=code,
        result={"step": name},
        envelope_status="error",
        emit_envelope=False,
    )


def test_full_stops_after_events_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    order: list[str] = []

    monkeypatch.setattr(
        "lpf.cli.scraping.run_events_step",
        lambda *a, **k: order.append("events") or _fail("events", 3),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_squads_step",
        lambda *a, **k: order.append("squads") or _ok("squads"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_birthdays_step",
        lambda *a, **k: order.append("birthdays") or _ok("birthdays"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_crests_step",
        lambda *a, **k: order.append("crests") or _ok("crests"),
    )

    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "full"])
    assert excinfo.value.code == 3
    assert order == ["events"]
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "scrape full"
    assert payload["result"]["stopped_at"] == "events"
    assert "squads" not in payload["result"]["steps"]
    assert payload["result"]["steps"]["events"]["exit_code"] == 3


def test_full_stops_after_squads_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    order: list[str] = []

    monkeypatch.setattr(
        "lpf.cli.scraping.run_events_step",
        lambda *a, **k: order.append("events") or _ok("events"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_squads_step",
        lambda *a, **k: order.append("squads") or _fail("squads", 1),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_birthdays_step",
        lambda *a, **k: order.append("birthdays") or _ok("birthdays"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_crests_step",
        lambda *a, **k: order.append("crests") or _ok("crests"),
    )

    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "full"])
    assert excinfo.value.code == 1
    assert order == ["events", "squads"]
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["stopped_at"] == "squads"
    assert "birthdays" not in payload["result"]["steps"]


def test_full_runs_all_steps_in_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    order: list[str] = []

    monkeypatch.setattr(
        "lpf.cli.scraping.run_events_step",
        lambda *a, **k: order.append("events") or _ok("events"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_squads_step",
        lambda *a, **k: order.append("squads") or _ok("squads"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_birthdays_step",
        lambda *a, **k: order.append("birthdays") or _ok("birthdays"),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_crests_step",
        lambda *a, **k: order.append("crests") or _ok("crests"),
    )

    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data), "scrape", "full"])
    assert excinfo.value.code == 0
    assert order == ["events", "squads", "birthdays", "crests"]
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "scrape full"
    assert payload["status"] == "ok"
    assert payload["result"]["stopped_at"] is None
    assert list(payload["result"]["steps"]) == [
        "events",
        "squads",
        "birthdays",
        "crests",
    ]
