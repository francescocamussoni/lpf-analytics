"""Quickstart scenarios for shot maps (T036) against versioned fixtures.

Walks specs/005-shot-map-viz/quickstart.md: API vs-rival, CLI vs-rival without
PNG, player CLI, error cases, and ``analyze shots`` remaining stats-only.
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
from lpf.analytics.viz.style import format_legend_count
from lpf.cli.app import main

_TORNEO = "apertura"
_EQUIPO = "home-fc"
_RIVAL = "away-fc"
_FECHA = "fecha-01"
_JUGADOR = "player-home-shooter"


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, "sm_complete")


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


def test_quickstart_1_api_vs_rival_does_not_write_png(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    before = _png_files(tmp_path, fixture_data_root)

    result = lpf.analytics.plot_shot_map_vs_rival(
        _EQUIPO,
        anio=2026,
        torneo=_TORNEO,
        rival=_RIVAL,
        fecha=_FECHA,
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "match-vs-rival"
        text = _figure_text(result["figure"])
        goles = result["legend"]["goles"]
        assert isinstance(goles, tuple)
        assert format_legend_count("goles", goles[0]) in text
        assert format_legend_count("goles", goles[1]) in text
        assert "Goles" in text
        assert "Al arco" in text
    finally:
        plt.close(result["figure"])

    assert _png_files(tmp_path, fixture_data_root) == before
    assert not list(tmp_path.glob("*.png"))


def test_quickstart_2_cli_vs_rival_json_without_png(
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
            "shot-map",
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
        ],
    )
    assert payload["command"] == "analyze shot-map"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["scope"] == "match-vs-rival"
    assert "goles" in result["legend"]
    assert "output_path" not in payload
    assert _png_files(tmp_path, fixture_data_root) == before


def test_quickstart_3_cli_player_tournament(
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
            "shot-map",
            "--anio",
            "2026",
            "--torneo",
            _TORNEO,
            "--equipo",
            _EQUIPO,
            "--jugador",
            _JUGADOR,
        ],
    )
    result = payload["result"]
    assert result["scope"] == "player-tournament"
    assert result["jugador_id"] == _JUGADOR
    assert isinstance(result["legend"]["goles"], int)
    assert result["figure_built"] is True
    assert "output_path" not in payload
    assert _png_files(tmp_path, fixture_data_root) == before

    api = lpf.analytics.plot_shot_map_player(
        _EQUIPO,
        anio=2026,
        torneo=_TORNEO,
        jugador=_JUGADOR,
    )
    try:
        assert api["jugador_id"] == _JUGADOR
        assert api["total_shots"] == result["total_shots"]
    finally:
        plt.close(api["figure"])


def test_quickstart_4_missing_fixture_is_explicit(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(FileNotFoundError, match="2099-01-01"):
        lpf.analytics.plot_shot_map_vs_rival(
            _EQUIPO,
            anio=2026,
            torneo=_TORNEO,
            rival=_RIVAL,
            fecha="2099-01-01",
        )

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(tmp_path / "data"),
                "analyze",
                "shot-map",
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
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code not in (0, None)
    text = f"{captured.out}\n{captured.err}"
    assert "2099-01-01" in text
    assert "no such command" not in text.lower()


def test_quickstart_4_mixed_selectors_and_shots_stay_stats(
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
                "shot-map",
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
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code not in (0, None)
    mixed = f"{captured.out}\n{captured.err}".lower()
    assert "jugador" in mixed or "alcance" in mixed

    stats = lpf.analytics.analyze_shots(equipo=_EQUIPO, anio=2026, torneo=_TORNEO)
    assert "total_shots" in stats
    assert "figure" not in stats
    assert "figure_built" not in stats

    shots = _cli_ok(
        capsys,
        [
            "--json",
            "--data-dir",
            str(tmp_path / "data"),
            "analyze",
            "shots",
            "--equipo",
            _EQUIPO,
            "--anio",
            "2026",
            "--torneo",
            _TORNEO,
        ],
    )
    assert shots["command"] == "analyze shots"
    assert "total_shots" in shots["result"]
    assert "figure_built" not in shots["result"]
