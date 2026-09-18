"""US4: danger heatmap figure vs general heatmap (T025)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics


@pytest.fixture(autouse=True)
def _configure_fixtures(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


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


def test_danger_heatmap_kind_header_and_subset() -> None:
    general = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    danger = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    try:
        assert danger["kind"] == "danger_passes"
        assert general["kind"] == "passes"
        assert danger["total_passes"] <= general["total_passes"]
        assert danger["total_passes"] == 2
        text = _figure_text(danger["figure"])
        assert "Pases de peligro" in text
        assert "Pases de peligro" not in _figure_text(general["figure"])
    finally:
        _close(general)
        _close(danger)
