"""Smoke: plot_final_third_entries returns a figure."""

from __future__ import annotations

import matplotlib.pyplot as plt

from lpf.analytics.analysis.final_third_entries import FinalThirdEntry, pack_entries
from lpf.analytics.viz.final_third_entries import plot_final_third_entries


def test_plot_final_third_entries_smoke() -> None:
    result = pack_entries(
        [
            FinalThirdEntry(
                x0=50.0,
                y0=10.0,
                x1=75.0,
                y1=10.0,
                zone_id="near-0",
                shot_xg=0.4,
                goal=True,
            )
        ],
        scope="tournament",
        lado="favor",
        equipo="rosario-central",
        anio=2026,
        torneo="apertura",
        n_matches=1,
    )
    plotted = plot_final_third_entries(result)
    try:
        assert plotted["figure"] is not None
        assert plotted["n_entries"] == 1
        assert plotted["xg_published"] == result["xg_published"]
    finally:
        plt.close(plotted["figure"])
