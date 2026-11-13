"""Smoke tests for analyze_pass_heatmap."""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def setup_config(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_analyze_pass_heatmap_tournament_scope():
    stats = lpf.analytics.analyze_pass_heatmap(
        equipo="home-team",
        anio=2026, torneo="apertura",
    )
    assert stats["total_passes"] == 4
    assert stats["scope"] == "tournament"
    assert 0.0 <= stats["peak_zone_x"] <= 105.0
    assert 0.0 <= stats["peak_zone_y"] <= 68.0


def test_analyze_pass_heatmap_match_scope():
    stats = lpf.analytics.analyze_pass_heatmap(
        equipo="home-team",
        partido="test_match_001",
        anio=2026, torneo="apertura",
    )
    assert stats["total_passes"] == 2
    assert stats["scope"] == "match"
    assert 0.0 <= stats["peak_zone_x"] <= 105.0
    assert 0.0 <= stats["peak_zone_y"] <= 68.0


def test_analyze_pass_heatmap_neither_selector_raises():
    with pytest.raises(ValueError, match="torneo or partido"):
        lpf.analytics.analyze_pass_heatmap(equipo="home-team")


def test_analyze_pass_heatmap_mismatched_torneo_raises():
    with pytest.raises(FileNotFoundError, match="does not involve"):
        lpf.analytics.analyze_pass_heatmap(
            equipo="home-team",
            anio=2026,
            torneo="nonexistent-torneo",
            partido="test_match_001",
        )


def test_analyze_pass_heatmap_is_stats_without_figure_or_bins() -> None:
    import inspect

    signature = inspect.signature(lpf.analytics.analyze_pass_heatmap)
    assert "bins_x" not in signature.parameters
    assert "bins_y" not in signature.parameters
    assert "figure" not in signature.parameters

    stats = lpf.analytics.analyze_pass_heatmap(
        equipo="home-team",
        anio=2026, torneo="apertura",
    )
    assert "figure" not in stats
    assert "bins_x" not in stats
    assert "bins_y" not in stats
    assert "figure_built" not in stats
    assert "total_passes" in stats
    assert "peak_zone_x" in stats
    assert "peak_zone_y" in stats
    assert stats["scope"] == "tournament"


def test_analyze_heatmap_cli_has_partido_not_bins(
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from lpf.cli.app import main

    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "heatmap", "--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    assert "--partido" in text
    assert "--bins-x" not in text
    assert "--bins-y" not in text
    assert "--rival" not in text

    with pytest.raises(SystemExit) as run_info:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "heatmap",
                "--equipo",
                "home-team",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )
    assert run_info.value.code in (0, None)
    import json

    payload = json.loads(capsys.readouterr().out)
    result = payload["result"]
    assert "figure_built" not in result
    assert "peak_zone_x" in result
    assert "total_passes" in result
    assert payload["command"] == "analyze heatmap"
