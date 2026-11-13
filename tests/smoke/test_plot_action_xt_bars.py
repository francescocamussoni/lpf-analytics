"""Smoke: plot_action_xt_bars returns a figure."""

from __future__ import annotations

import shutil
from pathlib import Path

import lpf.analytics as analytics

_FIXTURES = (
    Path(__file__).resolve().parents[1] / "fixtures" / "events" / "action-xt-torneo"
)


def test_plot_action_xt_bars_smoke(tmp_path: Path) -> None:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "action-xt-torneo")
    analytics.configure(data_root=tmp_path)
    model, _ = analytics.fit_action_xt(random_state=0)
    result = analytics.plot_action_xt_bars(
        model,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
    )
    assert result["figure"] is not None
    assert result["torneo"] == "action-xt-torneo"
