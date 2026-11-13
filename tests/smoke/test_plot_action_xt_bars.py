"""Smoke: plot_action_xt_bars returns a figure."""

from __future__ import annotations

import shutil
from pathlib import Path

import lpf.analytics as analytics

_FIXTURES = (
    Path(__file__).resolve().parents[1] / "fixtures" / "events" / "action-xt-torneo"
)


def test_plot_action_xt_bars_smoke(tmp_path: Path) -> None:
    from event_layout import configure_matches

    configure_matches(tmp_path, "axt_match_001")
    model, _ = analytics.fit_action_xt(random_state=0)
    result = analytics.plot_action_xt_bars(
        model,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    assert result["figure"] is not None
    assert result["torneo"] == "apertura"
