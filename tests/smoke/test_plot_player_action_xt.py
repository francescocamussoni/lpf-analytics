"""Smoke: plot_player_action_xt returns a figure."""

from __future__ import annotations

import matplotlib.pyplot as plt

from lpf.analytics.analysis.player_action_xt import PlayerAction, pack_player_actions
from lpf.analytics.viz.player_action_xt import plot_player_action_xt


def test_plot_player_action_xt_smoke() -> None:
    result = pack_player_actions(
        [
            PlayerAction(
                event_id="pass-1",
                kind="pass",
                x0=40.0,
                y0=34.0,
                x1=70.0,
                y1=30.0,
                threat=0.18,
                minute=23,
                fecha="fecha-08",
            )
        ],
        scope="match",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=1,
        rival="newell-s-old-boys",
        fecha="fecha-08",
    )
    plotted = plot_player_action_xt(result)
    try:
        assert plotted["figure"] is not None
        assert plotted["n_actions"] == 1
        assert plotted["threat_published"] == result["threat_published"]
    finally:
        plt.close(plotted["figure"])
