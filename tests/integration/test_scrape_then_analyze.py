"""Scrape then analyze on one shared data root (T047 / US3, SC-008).

The fixture-backed cycle always runs: events land under a temp root (as
ingestion would write them) and analysis reads them via ``LPF_DATA_ROOT``
with no extra path flags.

The real-corpus variant is skipped unless ``LPF_DATA_ROOT`` points at a tree
with events.  Live ``scrape events`` is not invoked here (network); T053 covers
scenario 4 against a live tree when present.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from lpf.cli.app import main


def _seed(root: Path, fixture_data_root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fixture_data_root / "events", root / "events", dirs_exist_ok=True)
    shutil.copytree(fixture_data_root / "players", root / "players", dirs_exist_ok=True)
    return root


def test_fixture_cycle_status_then_shots_without_repeating_path(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Collect (fixture files on disk) → analyze, one env root, no --data-dir."""
    root = _seed(tmp_path / "corpus", fixture_data_root)
    monkeypatch.setenv("LPF_DATA_ROOT", str(root))

    with pytest.raises(SystemExit) as scrape_exit:
        main(["--json", "scrape", "status"])
    assert scrape_exit.value.code == 0
    status = json.loads(capsys.readouterr().out)
    assert Path(status["data_root"]["path"]) == root.resolve()
    assert status["data_root"]["origin"] == "environment"
    assert status["command"] == "scrape status"

    with pytest.raises(SystemExit) as analyze_exit:
        main(
            [
                "--json",
                "analyze",
                "shots",
                "--equipo",
                "home-team",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )
    assert analyze_exit.value.code == 0
    shots = json.loads(capsys.readouterr().out)
    assert Path(shots["data_root"]["path"]) == root.resolve()
    assert shots["data_root"]["origin"] == "environment"
    assert shots["command"] == "analyze shots"
    assert shots["result"]["total_shots"] >= 0
    assert shots["result"]["scope"] == "tournament"


def _first_torneo_and_team(events_root: Path) -> tuple[str, str] | None:
    for torneo_dir in sorted(events_root.iterdir()):
        if not torneo_dir.is_dir():
            continue
        for team_dir in sorted(torneo_dir.iterdir()):
            if team_dir.is_dir():
                return torneo_dir.name, team_dir.name
    return None


@pytest.mark.requires_real_data
def test_real_corpus_status_then_shots_without_repeating_path(
    real_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pair = _first_torneo_and_team(real_data_root / "events")
    if pair is None:
        pytest.skip("events/ has no tournament/team directories")
    torneo, equipo = pair
    monkeypatch.setenv("LPF_DATA_ROOT", str(real_data_root))

    with pytest.raises(SystemExit) as scrape_exit:
        main(["--json", "scrape", "status"])
    assert scrape_exit.value.code == 0
    status = json.loads(capsys.readouterr().out)
    assert Path(status["data_root"]["path"]) == real_data_root.resolve()

    with pytest.raises(SystemExit) as analyze_exit:
        main(
            [
                "--json",
                "analyze",
                "shots",
                "--equipo",
                equipo,
                "--torneo",
                torneo,
            ]
        )
    assert analyze_exit.value.code == 0, capsys.readouterr()
    shots = json.loads(capsys.readouterr().out)
    assert Path(shots["data_root"]["path"]) == real_data_root.resolve()
    assert shots["command"] == "analyze shots"
    assert "total_shots" in shots["result"]
