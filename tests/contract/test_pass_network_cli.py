"""CLI contract for ``lpf analyze pass-network`` (T020–T022)."""

from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path

import pytest

from lpf.cli.app import main

_ANALYTICS_CLI = Path(__file__).resolve().parents[2] / "src" / "lpf" / "cli" / "analytics.py"
_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _isolated_cruce(tmp_path: Path, *event_paths: str) -> Path:
    root = tmp_path / "data"
    for relative in event_paths:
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


def _pass_network_cli_fn() -> ast.FunctionDef:
    tree = ast.parse(_ANALYTICS_CLI.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "analyze_pass_network_viz":
            return node
    pytest.fail("expected analyze_pass_network_viz command in lpf/cli/analytics.py")


def test_analyze_help_lists_pass_network(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    assert "pass-network" in text
    assert "network" in text


def test_pass_network_help_lists_required_flags_and_umbral_default(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "pass-network", "--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    for flag in ("--anio", "--torneo", "--equipo", "--rival", "--fecha", "--umbral", "--output"):
        assert flag in text, flag
    assert "--partido" not in text
    assert "--jugador" not in text
    assert "1" in text


def test_pass_network_json_envelope_without_output(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    data_root = _isolated_cruce(
        tmp_path,
        "2026/apertura/home-fc/away-fc/fecha-01/pn_complete.events.json",
    )
    monkeypatch.chdir(tmp_path)
    before = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    before |= {path.resolve() for path in fixture_data_root.rglob("*.png")}

    _run(
        [
            "--json",
            "--data-dir",
            str(data_root),
            "analyze",
            "pass-network",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
            "--equipo",
            "home-fc",
            "--rival",
            "away-fc",
            "--fecha",
            "1",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze pass-network"
    assert payload["status"] == "ok"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["scope"] == "club-match"
    assert result["umbral"] == 1
    assert result["total_passes"] == 4
    assert result["n_edges"] == 2
    assert result["n_nodes"] == 3
    assert result["centralisation_index"] == pytest.approx(0.625)
    assert result["sin_ubicacion"] == 1
    assert "output_path" not in payload
    selectors = payload["selectors"]
    assert selectors["anio"] == 2026
    assert selectors["torneo"] == "apertura"
    assert selectors["equipo"] == "home-fc"
    assert selectors["rival"] == "away-fc"
    assert selectors["fecha"] == "1"
    assert "umbral" not in selectors
    assert "partido" not in selectors
    assert "jugador" not in selectors

    after = {path.resolve() for path in tmp_path.rglob("*") if path.is_file()}
    after |= {path.resolve() for path in fixture_data_root.rglob("*.png")}
    assert after == before
    assert not list(tmp_path.glob("*.png"))


def test_pass_network_umbral_two_in_envelope(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    data_root = _isolated_cruce(
        tmp_path,
        "2026/apertura/home-fc/away-fc/fecha-01/pn_complete.events.json",
    )
    _run(
        [
            "--json",
            "--data-dir",
            str(data_root),
            "analyze",
            "pass-network",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
            "--equipo",
            "home-fc",
            "--rival",
            "away-fc",
            "--fecha",
            "1",
            "--umbral",
            "2",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert "umbral" not in payload["selectors"]
    result = payload["result"]
    assert result["umbral"] == 2
    assert result["n_edges"] == 1
    assert result["total_passes"] == 3


def test_pass_network_missing_fecha_exit_nonzero(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "pass-network",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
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
    assert "fecha" in text


def test_pass_network_cli_rejects_partido_and_jugador_flags(
    capsys: pytest.CaptureFixture[str],
) -> None:
    names = {arg.arg for arg in _pass_network_cli_fn().args.args}
    assert "partido" not in names
    assert "jugador" not in names
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "analyze",
                "pass-network",
                "--partido",
                "any",
            ]
        )
    assert excinfo.value.code not in (0, None)
    text = capsys.readouterr().err.lower()
    assert "no such option" in text or "unexpected" in text or "partido" in text


def test_pass_network_cli_writes_png_only_with_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    destination = tmp_path / "red.png"
    data_root = _isolated_cruce(
        tmp_path,
        "2026/apertura/home-fc/away-fc/fecha-01/pn_complete.events.json",
    )
    _run(
        [
            "--json",
            "--data-dir",
            str(data_root),
            "analyze",
            "pass-network",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
            "--equipo",
            "home-fc",
            "--rival",
            "away-fc",
            "--fecha",
            "1",
            "--output",
            str(destination),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["output_path"] == str(destination)
    assert destination.is_file()
    assert destination.stat().st_size > 0


def test_analyze_network_cli_stays_stats_with_repeatable_partido(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run(
        [
            "--json",
            "--data-dir",
            str(fixture_data_root),
            "analyze",
            "network",
            "--equipo",
            "home-team",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
            "--partido",
            "test_match_001",
            "--partido",
            "test_match_002",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze network"
    result = payload["result"]
    assert result["matches_aggregated"] == 2
    assert "figure_built" not in result
    assert "figure" not in result
    assert "umbral" not in result
    assert "n_edges" not in result


def test_plot_pass_network_signature_has_no_partido_or_jugador() -> None:
    from lpf.analytics import plot_pass_network
    from lpf.analytics.viz.pass_network import PassNetwork

    public = inspect.signature(plot_pass_network)
    club = inspect.signature(PassNetwork.club)
    for params in (public.parameters, club.parameters):
        assert "partido" not in params
        assert "jugador" not in params
        assert params["umbral"].default == 1
    assert public.parameters["anio"].kind is inspect.Parameter.KEYWORD_ONLY
    assert public.parameters["torneo"].kind is inspect.Parameter.KEYWORD_ONLY
    assert public.parameters["rival"].kind is inspect.Parameter.KEYWORD_ONLY
    assert public.parameters["fecha"].kind is inspect.Parameter.KEYWORD_ONLY
    assert "meta" in club.parameters
    assert "equipo" in public.parameters
