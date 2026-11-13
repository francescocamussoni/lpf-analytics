"""Quickstart scenarios for player pass maps (T022) against versioned fixtures.

Walks specs/006-pass-map-viz/quickstart.md: API player-match, CLI without PNG,
missing --jugador, missing fixture, and ``analyze passes`` remaining stats-only.
"""

from __future__ import annotations

from event_layout import configure_matches

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.viz.style import (
    AWAY_COLOR,
    HOME_COLOR,
    PASS_COMPLETED_COLOR,
    PASS_FAILED_COLOR,
    format_pass_legend_count,
)
from lpf.cli.app import main

_TORNEO = "apertura"
_EQUIPO = "home-fc"
_RIVAL = "away-fc"
_FECHA = "fecha-01"
_JUGADOR = "player-pass-map-001"
_PARTIDO = "pm_complete"


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pm_complete')


def _figure_text(figure) -> str:
    chunks: list[str] = []
    for artist in figure.findobj(lambda obj: hasattr(obj, "get_text")):
        try:
            text = artist.get_text()
        except TypeError:
            continue
        if text:
            chunks.append(str(text))
    return "\n".join(chunks)


def _png_files(*roots: Path) -> set[Path]:
    found: set[Path] = set()
    for root in roots:
        found.update(path.resolve() for path in root.rglob("*.png"))
    return found


def _cli_ok(capsys: pytest.CaptureFixture[str], argv: list[str]) -> dict:
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured
    return json.loads(captured.out)


def test_quickstart_1_api_player_match_does_not_write_png(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    before = _png_files(tmp_path, fixture_data_root)

    result = lpf.analytics.plot_pass_map_player(
        _EQUIPO,
        anio=2026,
        torneo=_TORNEO,
        rival=_RIVAL,
        fecha=_FECHA,
        jugador=_JUGADOR,
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "player-match"
        assert result["legend"]["completados"] == 1
        assert result["legend"]["fallidos"] == 1
        assert result["total_passes"] == 2
        assert result["sin_ubicacion"] == 2
        text = _figure_text(result["figure"])
        assert format_pass_legend_count("completados", 1) in text
        assert format_pass_legend_count("fallidos", 1) in text
        assert PASS_COMPLETED_COLOR != HOME_COLOR
        assert PASS_COMPLETED_COLOR != AWAY_COLOR
        assert PASS_FAILED_COLOR != HOME_COLOR
        assert PASS_FAILED_COLOR != AWAY_COLOR
        assert {PASS_COMPLETED_COLOR, PASS_FAILED_COLOR}.isdisjoint(
            {HOME_COLOR, AWAY_COLOR}
        )
    finally:
        plt.close(result["figure"])

    assert _png_files(tmp_path, fixture_data_root) == before
    assert not list(tmp_path.glob("*.png"))


def test_quickstart_2_cli_json_without_png(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    before = _png_files(tmp_path, fixture_data_root)

    payload = _cli_ok(
        capsys,
        [
            "--json",
            "--data-dir",
            str(tmp_path / "data"),
            "analyze",
            "pass-map",
            "--anio",
            "2026",
            "--torneo",
            _TORNEO,
            "--equipo",
            _EQUIPO,
            "--rival",
            _RIVAL,
            "--fecha",
            _FECHA,
            "--jugador",
            _JUGADOR,
        ],
    )
    assert payload["command"] == "analyze pass-map"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["scope"] == "player-match"
    assert result["legend"]["completados"] == 1
    assert result["legend"]["fallidos"] == 1
    assert "output_path" not in payload
    assert _png_files(tmp_path, fixture_data_root) == before
    assert not list(tmp_path.glob("*.png"))


def test_quickstart_3_missing_jugador_is_cli_error(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(tmp_path / "data"),
                "analyze",
                "pass-map",
                "--anio",
                "2026",
                "--torneo",
                _TORNEO,
                "--equipo",
                _EQUIPO,
                "--rival",
                _RIVAL,
                "--fecha",
                _FECHA,
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code not in (0, None)
    text = f"{captured.out}\n{captured.err}".lower()
    assert "jugador" in text
    assert "no such command" not in text


def test_quickstart_3_missing_fixture_is_explicit(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(FileNotFoundError, match="2099-01-01"):
        lpf.analytics.plot_pass_map_player(
            _EQUIPO,
            anio=2026,
            torneo=_TORNEO,
            rival=_RIVAL,
            fecha="2099-01-01",
            jugador=_JUGADOR,
        )

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(tmp_path / "data"),
                "analyze",
                "pass-map",
                "--anio",
                "2026",
                "--torneo",
                _TORNEO,
                "--equipo",
                _EQUIPO,
                "--rival",
                _RIVAL,
                "--fecha",
                "2099-01-01",
                "--jugador",
                _JUGADOR,
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code not in (0, None)
    text = f"{captured.out}\n{captured.err}"
    assert "2099-01-01" in text
    assert "no such command" not in text.lower()


def test_quickstart_3_analyze_passes_stays_stats(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stats = lpf.analytics.analyze_passes(
        equipo=_EQUIPO,
        partido=_PARTIDO,
        anio=2026,
        torneo=_TORNEO,
    )
    assert stats["total_passes"] == 7
    assert "figure" not in stats
    assert "figure_built" not in stats

    payload = _cli_ok(
        capsys,
        [
            "--json",
            "--data-dir",
            str(tmp_path / "data"),
            "analyze",
            "passes",
            "--equipo",
            _EQUIPO,
            "--partido",
            _PARTIDO,
            "--anio",
            "2026",
            "--torneo",
            _TORNEO,
        ],
    )
    assert payload["command"] == "analyze passes"
    assert payload["result"]["total_passes"] == 7
    assert "figure_built" not in payload["result"]
