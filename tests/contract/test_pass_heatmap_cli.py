"""CLI contract for ``lpf analyze pass-heatmap`` and ``danger-pass-heatmap`` (T033)."""

from __future__ import annotations

import ast
import inspect
import json
import re
from pathlib import Path

import pytest

from lpf.cli.app import main

_ANALYTICS_CLI = Path(__file__).resolve().parents[2] / "src" / "lpf" / "cli" / "analytics.py"
_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_PH_COMPLETE = "2026/apertura/home-fc/away-fc/fecha-01/ph_complete.events.json"


def _isolated_cruce(tmp_path: Path, relative: str) -> Path:
    """Copy one canonical file so a fecha-01 folder resolves to a single match."""
    root = tmp_path / "data"
    source = _FIXTURES / "events" / relative
    destination = root / "events" / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(source.read_bytes())
    players = root / "players"
    players.mkdir(parents=True, exist_ok=True)
    for player_file in (_FIXTURES / "players").iterdir():
        if player_file.is_file():
            (players / player_file.name).write_bytes(player_file.read_bytes())
    return root


def _run(args: list[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    if excinfo.value.code not in (0, None):
        raise SystemExit(excinfo.value.code)


def _cli_fn(name: str) -> ast.FunctionDef:
    tree = ast.parse(_ANALYTICS_CLI.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    pytest.fail(f"expected {name} in lpf/cli/analytics.py")


@pytest.mark.parametrize(
    ("command", "fn_name"),
    (
        ("pass-heatmap", "analyze_pass_heatmap_viz"),
        ("danger-pass-heatmap", "analyze_danger_pass_heatmap_viz"),
    ),
)
def test_heatmap_viz_help_lists_flags_without_partido_jugador(
    command: str,
    fn_name: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", command, "--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    for flag in (
        "--torneo",
        "--equipo",
        "--rival",
        "--fecha",
        "--bins-x",
        "--bins-y",
        "--jugadores",
        "--output",
    ):
        assert flag in text, flag
    help_flags = set(re.findall(r"--[a-z0-9-]+", text))
    assert "--jugador" not in help_flags
    names = {arg.arg for arg in _cli_fn(fn_name).args.args}
    assert "partido" not in names
    assert "jugador" not in names


def test_pass_heatmap_json_envelope_without_output(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    data_root = _isolated_cruce(tmp_path, _PH_COMPLETE)
    monkeypatch.chdir(tmp_path)
    before = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    before |= {path.resolve() for path in fixture_data_root.rglob("*.png")}

    _run(
        [
            "--json",
            "--data-dir",
            str(data_root),
            "analyze",
            "pass-heatmap",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
            "--equipo",
            "home-fc",
            "--rival",
            "away-fc",
            "--fecha",
            "fecha-01",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze pass-heatmap"
    assert payload["status"] == "ok"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["kind"] == "passes"
    assert result["scope"] == "club-match"
    assert result["bins_x"] == 6
    assert result["bins_y"] == 5
    assert result["total_passes"] == 9
    assert "output_path" not in payload
    selectors = payload["selectors"]
    assert "partido" not in selectors
    assert "jugador" not in selectors
    assert "bins_x" not in selectors

    after = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    after |= {path.resolve() for path in fixture_data_root.rglob("*.png")}
    assert after == before
    assert not list(tmp_path.glob("*.png"))


def test_danger_pass_heatmap_json_tournament_envelope(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run(
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "danger-pass-heatmap",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
            "--equipo",
            "home-fc",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze danger-pass-heatmap"
    result = payload["result"]
    assert result["figure_built"] is True
    assert result["kind"] == "danger_passes"
    assert result["scope"] == "club-tournament"
    assert result["bins_x"] == 6
    assert result["matches_aggregated"] >= 2
    assert "figure" not in result


def test_pass_heatmap_xor_rival_without_fecha_exits_nonzero(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "pass-heatmap",
                "--torneo",
                "pass-heatmap-torneo",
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


def test_plot_signatures_have_no_partido_or_jugador() -> None:
    from lpf.analytics import plot_danger_pass_heatmap, plot_pass_heatmap

    for fn in (plot_pass_heatmap, plot_danger_pass_heatmap):
        params = inspect.signature(fn).parameters
        assert "partido" not in params
        assert "jugador" not in params
        assert params["rival"].default is None
        assert params["fecha"].default is None
        assert params["bins_x"].default == 6
        assert params["bins_y"].default == 5
        assert params["jugadores"].default is False
