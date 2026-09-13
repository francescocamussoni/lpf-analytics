"""Quickstart scenarios 2 and 2b (T045 / US2)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from lpf.cli.app import main

_REPO_ROOT = Path(__file__).resolve().parents[2]
_REAL_TORNEO = "liga-profesional-argentina-2026"


def _run_module(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "lpf", *args],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )


def test_scenario_2_help_lists_groups_and_selectors() -> None:
    root = _run_module("--help")
    assert root.returncode == 0, root.stderr
    root_text = root.stdout + root.stderr
    assert "scrape" in root_text
    assert "analyze" in root_text

    scrape = _run_module("scrape", "--help")
    assert scrape.returncode == 0, scrape.stderr
    for command in ("discover", "run", "status"):
        assert command in (scrape.stdout + scrape.stderr)

    analyze = _run_module("analyze", "--help")
    assert analyze.returncode == 0, analyze.stderr
    for command in ("shots", "passes", "network", "heatmap", "radar", "xg-fit"):
        assert command in (analyze.stdout + analyze.stderr)

    shots = _run_module("analyze", "shots", "--help")
    assert shots.returncode == 0, shots.stderr
    shots_text = shots.stdout + shots.stderr
    assert "--torneo" in shots_text
    assert "--equipo" in shots_text
    assert "--partido" in shots_text

    discover = _run_module("scrape", "discover", "--help")
    assert discover.returncode == 0, discover.stderr
    discover_text = discover.stdout + discover.stderr
    assert "--torneo" in discover_text
    assert "--equipo" in discover_text


def test_scenario_2_shots_writes_figure_on_fixtures(
    fixture_data_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / "shots.png"
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "shots",
                "--equipo",
                "home-team",
                "--torneo",
                "test-torneo",
                "--output",
                str(dest),
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze shots"
    assert payload["status"] == "ok"
    assert dest.is_file()
    assert dest.stat().st_size > 0


@pytest.mark.requires_real_data
def test_scenario_2_shots_on_real_data(real_data_root: Path, tmp_path: Path) -> None:
    rosario = real_data_root / "events" / _REAL_TORNEO / "rosario-central"
    if not rosario.is_dir():
        pytest.skip("rosario-central not in configured data root")
    dest = tmp_path / "shots.png"
    result = _run_module(
        "--data-dir",
        str(real_data_root),
        "analyze",
        "shots",
        "--equipo",
        "rosario-central",
        "--torneo",
        _REAL_TORNEO,
        "--output",
        str(dest),
    )
    assert result.returncode == 0, result.stderr
    assert dest.is_file()
    assert dest.stat().st_size > 0
    combined = result.stdout + result.stderr
    assert "analyze shots" in combined or "total_shots" in combined


def test_scenario_2b_passes_without_partido_exits_2() -> None:
    result = _run_module("analyze", "passes", "--equipo", "rosario-central")
    assert result.returncode == 2, (
        f"expected exit 2, got {result.returncode}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    combined = (result.stdout + result.stderr).lower()
    assert "partido" in combined
