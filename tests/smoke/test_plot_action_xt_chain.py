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
    shutil.copytree(_FIXTURES, tmp_path / "events" / "action-xt-torneo")
    analytics.configure(data_root=tmp_path)
    model, _ = analytics.fit_action_xt(random_state=0)
    result = plot_action_xt_chain_rank(
        model,
        rank=1,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
        n=5,
    )
    assert result["figure"] is not None
    assert result["chain_id"]

    from lpf.analytics.viz.action_xt import plot_action_xt_chain_ranks

    bundle = plot_action_xt_chain_ranks(
        model,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
        n=2,
        rank=None,
        goal_end=None,
    )
    assert bundle["n_returned"] == 2
    assert len(bundle["plots"]) == 2
