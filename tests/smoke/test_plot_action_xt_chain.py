"""Smoke: plot_action_xt_chain returns a figure."""

from __future__ import annotations

import shutil
from pathlib import Path

import lpf.analytics as analytics
from lpf.analytics.viz.action_xt import plot_action_xt_chain_rank

_FIXTURES = (
    Path(__file__).resolve().parents[1] / "fixtures" / "events" / "action-xt-torneo"
)


def test_plot_action_xt_chain_smoke(tmp_path: Path) -> None:
    from event_layout import configure_matches

    configure_matches(tmp_path, "axt_match_001")
    model, _ = analytics.fit_action_xt(random_state=0)
    result = plot_action_xt_chain_rank(
        model,
        rank=1,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
        n=5,
    )
    assert result["figure"] is not None
    assert result["chain_id"]

    from lpf.analytics.viz.action_xt import plot_action_xt_chain_ranks

    bundle = plot_action_xt_chain_ranks(
        model,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
        n=2,
        rank=None,
        goal_end=None,
    )
    assert bundle["n_returned"] == 2
    assert len(bundle["plots"]) == 2
