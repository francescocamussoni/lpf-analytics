"""Smoke tests for plot_pass_network (T016)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pn_complete')


def test_plot_pass_network_returns_figure() -> None:
    result = lpf.analytics.plot_pass_network(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "club-match"
        assert result["umbral"] == 1
        assert result["total_passes"] == 4
        assert result["n_edges"] == 2
        assert result["n_nodes"] == 3
        assert result["centralisation_index"] == pytest.approx(0.625)
        assert result["sin_ubicacion"] == 1
        assert result["cobertura_incompleta"] is False
    finally:
        plt.close(result["figure"])
