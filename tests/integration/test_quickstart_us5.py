"""Quickstart scenarios 5, 6 and 8 (T073 / US5).

Fixture-backed cases always run.  Scenario 5 against a live Liga Profesional
tree is skipped unless ``LPF_DATA_ROOT`` points at that corpus.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pytest

from lpf.analytics.viz.style import format_coverage_footer
from lpf.cli.app import main
from lpf.core.coverage import CoverageSummary

_REPO_ROOT = Path(__file__).resolve().parents[2]
_REAL_TORNEO = "liga-profesional-argentina-2026"
_COVERAGE_KEYS = ("complete", "partial", "missing", "unknown", "total")


def _run_module(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "lpf", *args],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )


def _json_ok(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[dict, str, str]:
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured
    payload = json.loads(captured.out)
    return payload, captured.out, captured.err


def _assert_coverage_object(coverage: object) -> dict[str, int]:
    assert isinstance(coverage, dict), coverage
    assert tuple(sorted(coverage)) == tuple(sorted(_COVERAGE_KEYS))
    counts = {key: int(coverage[key]) for key in _COVERAGE_KEYS}
    assert counts["total"] == (
        counts["complete"] + counts["partial"] + counts["missing"] + counts["unknown"]
    )
    return counts


# ---------------------------------------------------------------------------
# Scenario 5 — Declaración de cobertura (SC-010)
# ---------------------------------------------------------------------------


def test_scenario_5_json_coverage_and_figure_footer(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dest = tmp_path / "shots.png"
    payload, stdout, _err = _json_ok(
        capsys,
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "shots",
            "--equipo",
            "alpha-fc",
            "--torneo",
            "coverage-mix-torneo",
            "--output",
            str(dest),
        ],
    )
    json.loads(stdout)
    assert payload["command"] == "analyze shots"
    counts = _assert_coverage_object(payload["coverage"])
    assert counts == {
        "complete": 1,
        "partial": 1,
        "missing": 1,
        "unknown": 2,
        "total": 5,
    }
    assert counts["unknown"] > 0
    assert counts["complete"] != counts["total"]
    assert dest.is_file()
    assert dest.stat().st_size > 0

    import lpf.analytics

    fig, stats = lpf.analytics.plot_shots(
        equipo="alpha-fc", torneo="coverage-mix-torneo"
    )
    try:
        footer = format_coverage_footer(stats["coverage"])
        assert footer in [artist.get_text() for artist in fig.texts]
        assert CoverageSummary(**payload["coverage"]) == stats["coverage"]
        assert footer == format_coverage_footer(CoverageSummary(**payload["coverage"]))
    finally:
        plt.close(fig)


@pytest.mark.requires_real_data
def test_scenario_5_shots_json_on_real_corpus(
    real_data_root: Path,
    tmp_path: Path,
) -> None:
    rosario = real_data_root / "events" / _REAL_TORNEO / "rosario-central"
    if not rosario.is_dir():
        pytest.skip("rosario-central not in configured data root")
    dest = tmp_path / "shots.png"
    result = _run_module(
        "--json",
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
    payload = json.loads(result.stdout)
    _assert_coverage_object(payload["coverage"])
    assert dest.is_file()


# ---------------------------------------------------------------------------
# Scenario 6 — Salida estructurada consumible (SC-011)
# ---------------------------------------------------------------------------


def test_scenario_6_status_and_radar_stdout_are_exclusive_json(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dest = tmp_path / "radar.png"
    status, status_out, status_err = _json_ok(
        capsys,
        ["--json", "--data-dir", str(fixture_data_root), "scrape", "status"],
    )
    radar, radar_out, radar_err = _json_ok(
        capsys,
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "radar",
            "--torneo",
            "test-torneo",
            "--output",
            str(dest),
        ],
    )

    assert status["command"] == "scrape status"
    assert radar["command"] == "analyze radar"
    assert radar["status"] == "ok"
    _assert_coverage_object(radar["coverage"])
    assert dest.is_file()

    for label, raw in (("status", status_out), ("radar", radar_out)):
        parsed = json.loads(raw)
        assert parsed["status"] in {"ok", "error"}, label
        assert "FETCH" not in raw
        assert "SKIP" not in raw

    combined_err = status_err + radar_err
    assert "FETCH" not in status_out + radar_out
    if "FETCH" in combined_err or "SKIP" in combined_err:
        assert "FETCH" not in status_out
        assert "SKIP" not in radar_out


def test_scenario_6_warnings_do_not_contaminate_json_stdout(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Mix-tree skips log on stderr; stdout remains one JSON document (SC-011)."""
    payload, stdout, _stderr = _json_ok(
        capsys,
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "shots",
            "--equipo",
            "alpha-fc",
            "--torneo",
            "coverage-mix-torneo",
        ],
    )
    json.loads(stdout)
    _assert_coverage_object(payload["coverage"])
    assert payload["coverage"]["unknown"] >= 1
    assert not stdout.lstrip().startswith("WARNING")
    assert "Coverage:" not in stdout


# ---------------------------------------------------------------------------
# Scenario 8 — Frontera arquitectónica (US5, SC-006) + purity (FR-019)
# ---------------------------------------------------------------------------


def test_scenario_8_contract_boundary_and_purity_suite_passes() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/contract/test_import_boundary.py",
            "tests/contract/test_purity.py",
            "-q",
            "--tb=line",
        ],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )
    assert result.returncode == 0, (
        f"quickstart scenario 8 expected a green contract suite\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
