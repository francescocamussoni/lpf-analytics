"""Quickstart scenarios for club pass networks (T026) against versioned fixtures.

Walks specs/007-pass-network-viz/quickstart.md: API default/explicit umbral,
umbral=2, CLI without PNG, and ``analyze network`` remaining stats-only.
"""

from __future__ import annotations

from event_layout import configure_matches

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection
from matplotlib.colors import to_rgba

import lpf.analytics
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.viz.style import AWAY_COLOR, HOME_COLOR
from lpf.cli.app import main

_TORNEO = "apertura"
_EQUIPO = "home-fc"
_RIVAL = "away-fc"
_FECHA = "fecha-01"


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pn_complete')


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


def _node_rgbs(figure) -> list[tuple[float, float, float]]:
    rgbs: list[tuple[float, float, float]] = []
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            if getattr(collection.get_offsets(), "size", 0) == 0:
                continue
            for color in collection.get_facecolors():
                rgbs.append(tuple(float(channel) for channel in color[:3]))
    return rgbs


def _plot(**kwargs: object) -> dict:
    params: dict[str, object] = {
        "anio": 2026,
        "torneo": _TORNEO,
        "rival": _RIVAL,
        "fecha": _FECHA,
    }
    params.update(kwargs)
    return lpf.analytics.plot_pass_network(_EQUIPO, **params)  # type: ignore[arg-type]


def test_quickstart_1_api_default_umbral_does_not_write_png(
    fixture_data_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    before = _png_files(tmp_path, fixture_data_root)

    default = _plot()
    explicit = _plot(umbral=1)
    try:
        assert default["figure"] is not None
        assert default["scope"] == "club-match"
        assert default["umbral"] == 1
        assert default["n_edges"] >= 1
        assert default["n_nodes"] >= 2
        assert default["total_passes"] == explicit["total_passes"]
        assert default["n_edges"] == explicit["n_edges"]
        assert default["n_nodes"] == explicit["n_nodes"]

        rgbs = _node_rgbs(default["figure"])
        primary = to_rgba(team_color(_EQUIPO, "primary"))[:3]
        home = to_rgba(HOME_COLOR)[:3]
        away = to_rgba(AWAY_COLOR)[:3]
        assert any(pytest.approx(primary, abs=0.08) == rgb for rgb in rgbs)
        assert not any(pytest.approx(home, abs=0.08) == rgb for rgb in rgbs)
        assert not any(pytest.approx(away, abs=0.08) == rgb for rgb in rgbs)
        assert "PassNetworkResultDict" in lpf.analytics.__all__
    finally:
        plt.close(default["figure"])
        plt.close(explicit["figure"])

    assert _png_files(tmp_path, fixture_data_root) == before
    assert not list(tmp_path.glob("*.png"))


def test_quickstart_2_umbral_two_and_invalid() -> None:
    default = _plot()
    raised = _plot(umbral=2)
    try:
        assert raised["umbral"] == 2
        assert raised["n_edges"] <= default["n_edges"]
        assert raised["n_edges"] == 1
        assert raised["total_passes"] == 3
        assert raised["n_nodes"] == 2
    finally:
        plt.close(default["figure"])
        plt.close(raised["figure"])

    with pytest.raises(ValueError, match="umbral"):
        _plot(umbral=0)


def test_quickstart_3_cli_json_without_png(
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
            "pass-network",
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
    assert payload["command"] == "analyze pass-network"
    result = payload["result"]
    assert result["figure_built"] is True
    assert "figure" not in result
    assert result["umbral"] == 1
    assert result["n_edges"] >= 1
    assert "output_path" not in payload
    assert "umbral" not in payload["selectors"]
    assert _png_files(tmp_path, fixture_data_root) == before
    assert not list(tmp_path.glob("*.png"))


def test_quickstart_4_analyze_network_stays_stats(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)
    stats = lpf.analytics.analyze_pass_network(
        equipo="home-team",
        partidos=["test_match_001"],
        anio=2026, torneo="apertura",
    )
    assert stats["matches_aggregated"] == 1
    assert stats["nodes"]
    assert stats["top_connections"]
    assert stats["betweenness_centrality"]
    assert "centralisation_index" in stats
    assert 0.0 <= stats["centralisation_index"] <= 1.0
    assert "figure" not in stats
    assert "umbral" not in stats

    payload = _cli_ok(
        capsys,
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
        ],
    )
    assert payload["command"] == "analyze network"
    result = payload["result"]
    assert "nodes" in result
    assert "top_connections" in result
    assert "betweenness_centrality" in result
    assert "centralisation_index" in result
    assert "figure_built" not in result
    assert "umbral" not in result
