"""CLI contract for ``lpf analyze shot-map`` (T016)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.cli.app import main


def _run(args: list[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    if excinfo.value.code not in (0, None):
        raise SystemExit(excinfo.value.code)


def test_analyze_help_lists_shot_map(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    assert "shot-map" in text


def test_shot_map_help_lists_vs_rival_flags(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "shot-map", "--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    for flag in ("--torneo", "--equipo", "--rival", "--fecha", "--output", "--jugador"):
        assert flag in text, flag


def test_shot_map_json_envelope_without_output(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    before = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    before |= {path.resolve() for path in fixture_data_root.rglob("*.png")}

    _run(
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "shot-map",
            "--torneo",
            "shot-map-torneo",
            "--equipo",
            "home-fc",
            "--rival",
            "away-fc",
            "--fecha",
            "2026-04-10",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze shot-map"
    assert payload["status"] == "ok"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["scope"] == "match-vs-rival"
    assert result["sin_ubicacion"] == 1
    assert result["scores"]["score_home"] == 2
    assert result["scores"]["score_away"] == 1
    assert "output_path" not in payload

    after = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    after |= {path.resolve() for path in fixture_data_root.rglob("*.png")}
    assert after == before
    assert not list(tmp_path.glob("*.png"))


def test_shot_map_mixed_selectors_exit_nonzero(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "shot-map",
                "--torneo",
                "shot-map-torneo",
                "--equipo",
                "home-fc",
                "--rival",
                "away-fc",
                "--fecha",
                "2026-04-10",
                "--jugador",
                "player-home-shooter",
            ]
        )
    assert excinfo.value.code not in (0, None)
    captured = capsys.readouterr()
    text = f"{captured.out}\n{captured.err}".lower()
    assert "no such command" not in text
    assert "jugador" in text or "alcance" in text or "selector" in text


def test_shot_map_incomplete_vs_rival_selectors_exit_nonzero(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "shot-map",
                "--torneo",
                "shot-map-torneo",
                "--equipo",
                "home-fc",
                "--rival",
                "away-fc",
            ]
        )
    assert excinfo.value.code not in (0, None)
    captured = capsys.readouterr()
    text = f"{captured.out}\n{captured.err}".lower()
    assert "no such command" not in text
    assert "fecha" in text or "alcance" in text or "selector" in text


def test_analyze_shots_remains_stats_only(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run(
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
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze shots"
    assert "total_shots" in payload["result"]
    assert "figure_built" not in payload["result"]


def test_shot_map_player_json_envelope_without_output(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    before = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    before |= {path.resolve() for path in fixture_data_root.rglob("*.png")}

    _run(
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "shot-map",
            "--torneo",
            "shot-map-torneo",
            "--equipo",
            "home-fc",
            "--jugador",
            "player-home-shooter",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze shot-map"
    assert payload["status"] == "ok"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["scope"] == "player-tournament"
    assert result["jugador_id"] == "player-home-shooter"
    assert result["total_shots"] == 4
    assert isinstance(result["legend"]["goles"], int)
    assert "output_path" not in payload

    after = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    after |= {path.resolve() for path in fixture_data_root.rglob("*.png")}
    assert after == before
    assert not list(tmp_path.glob("*.png"))
