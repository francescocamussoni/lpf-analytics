"""Smoke test: one momentum axis, and the figure writes nothing."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.analysis.match_momentum import momentum_result
from lpf.analytics.viz.match_momentum import plot_match_momentum


def test_one_axis_and_no_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = momentum_result(
        [],
        [(1, 12, "home", 0.08), (2, 60, "away", 0.04)],
        home_id="home",
        away_id="away",
        home_slug="rosario-central",
        away_slug="newell-s-old-boys",
        source="position",
        anio=2026,
        torneo="clausura",
        fecha="fecha-08",
    )
    before = set(tmp_path.iterdir())
    plotted = plot_match_momentum(result)
    panels = [ax for ax in plotted["figure"].axes if ax.get_label() == "momentum"]
    assert len(panels) == 1
    assert [int(tick) for tick in panels[0].get_xticks()] == [0, 15, 30, 45, 60, 75, 90]
    assert not panels[0].spines["bottom"].get_visible()
    texts = [text.get_text() for artist in plotted["figure"].axes for text in artist.texts]
    assert "Momentum" in texts
    assert any("fecha 8" in text for text in texts)
    assert plotted["source"] == "position"
    assert set(tmp_path.iterdir()) == before
    plt.close(plotted["figure"])
