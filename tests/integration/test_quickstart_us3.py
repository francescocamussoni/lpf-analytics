"""Quickstart scenarios 3, 3b, 3c, 3d and 4 (T053 / US3).

Fixture-backed cases always run.  Scenario 4 against a live Liga Profesional
tree is skipped unless ``LPF_DATA_ROOT`` points at that corpus.  Live
``scrape run`` is not invoked (network); the collect step is the canonical
events layout scrape would have written.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from lpf.cli.app import main

_ENV_VAR = "LPF_DATA_ROOT"
_REAL_TORNEO = "liga-profesional-argentina-2026"


def _seed(root: Path, fixture_data_root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fixture_data_root / "events", root / "events", dirs_exist_ok=True)
    shutil.copytree(fixture_data_root / "players", root / "players", dirs_exist_ok=True)
    return root


def _json_ok(capsys: pytest.CaptureFixture[str], argv: list[str]) -> dict:
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured
    return json.loads(captured.out)


def test_scenario_3_shared_env_root_status_then_radar(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Both commands use ``LPF_DATA_ROOT`` with no extra path flags."""
    root = _seed(tmp_path / "shared", fixture_data_root)
    dest = tmp_path / "radar.png"
    monkeypatch.setenv(_ENV_VAR, str(root))

    status = _json_ok(capsys, ["--json", "scrape", "status"])
    radar = _json_ok(
        capsys,
        [
            "--json",
            "analyze",
            "radar",
            "--torneo",
            "test-torneo",
            "--output",
            str(dest),
        ],
    )

    expected = root.resolve()
    for payload in (status, radar):
        assert Path(payload["data_root"]["path"]) == expected
        assert payload["data_root"]["origin"] == "environment"
    assert status["command"] == "scrape status"
    assert radar["command"] == "analyze radar"
    assert dest.is_file()
    assert dest.stat().st_size > 0


def test_scenario_3b_flag_beats_env_on_json_status(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_root = _seed(tmp_path / "from-env", fixture_data_root)
    flag_root = _seed(tmp_path / "from-flag", fixture_data_root)
    monkeypatch.setenv(_ENV_VAR, str(env_root))

    payload = _json_ok(
        capsys,
        ["--json", "--data-dir", str(flag_root), "scrape", "status"],
    )
    assert payload["data_root"]["origin"] == "explicit"
    assert Path(payload["data_root"]["path"]) == flag_root.resolve()


def test_scenario_3c_default_cwd_data_without_env(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv(_ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)
    default_root = _seed(tmp_path / "data", fixture_data_root)

    payload = _json_ok(capsys, ["--json", "scrape", "status"])
    assert payload["data_root"]["origin"] == "default"
    assert Path(payload["data_root"]["path"]) == default_root.resolve()


def test_scenario_3d_empty_root_exits_1_without_figure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv(_ENV_VAR, raising=False)
    empty = tmp_path / "vacia"
    empty.mkdir()
    (empty / "events").mkdir()
    dest = tmp_path / "radar.png"

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(empty),
                "analyze",
                "radar",
                "--torneo",
                "liga-profesional-argentina-2026",
                "--output",
                str(dest),
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code == 1
    assert "origin: explicit" in captured.err
    assert str(empty) in captured.err or empty.name in captured.err
    assert not dest.exists()


def test_scenario_4_analyze_finds_seeded_events_via_default_data(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """After events land in ``./data``, shots works with no extra path flags."""
    monkeypatch.delenv(_ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)
    _seed(tmp_path / "data", fixture_data_root)
    dest = tmp_path / "shots.png"

    payload = _json_ok(
        capsys,
        [
            "--json",
            "analyze",
            "shots",
            "--equipo",
            "home-team",
            "--torneo",
            "test-torneo",
            "--output",
            str(dest),
        ],
    )
    assert payload["data_root"]["origin"] == "default"
    assert Path(payload["data_root"]["path"]) == (tmp_path / "data").resolve()
    assert payload["command"] == "analyze shots"
    assert payload["result"]["total_shots"] >= 0
    assert dest.is_file()
    assert dest.stat().st_size > 0


@pytest.mark.requires_real_data
def test_scenario_4_shots_on_real_corpus_without_moving_files(
    real_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rosario = real_data_root / "events" / _REAL_TORNEO / "rosario-central"
    if not rosario.is_dir():
        pytest.skip("rosario-central not in configured data root")
    monkeypatch.setenv(_ENV_VAR, str(real_data_root))
    dest = tmp_path / "shots.png"

    payload = _json_ok(
        capsys,
        [
            "--json",
            "analyze",
            "shots",
            "--equipo",
            "rosario-central",
            "--torneo",
            _REAL_TORNEO,
            "--output",
            str(dest),
        ],
    )
    assert Path(payload["data_root"]["path"]) == real_data_root.resolve()
    assert payload["command"] == "analyze shots"
    assert "total_shots" in payload["result"]
    assert dest.is_file()
    assert dest.stat().st_size > 0
