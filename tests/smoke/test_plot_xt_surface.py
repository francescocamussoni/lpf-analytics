"""Smoke test for the position expected-threat surface."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex

from lpf.analytics.models.xt import N_ZONES, ThreatSurface, format_published
from lpf.analytics.viz.style import LEAGUE_NAME, XT_SURFACE_GREEN
from lpf.analytics.viz.xt import plot_xt_surface
from lpf.core.coverage import CoverageSummary


def _surface() -> ThreatSurface:
    xt = tuple(index / 1000.0 for index in range(N_ZONES))
    zeros = tuple(0.0 for _ in range(N_ZONES))
    counts = tuple(0 for _ in range(N_ZONES))
    row = tuple(0.0 for _ in range(N_ZONES))
    return ThreatSurface(
        xt=xt,
        move_probability=zeros,
        shot_probability=zeros,
        goal_probability=zeros,
        transition=tuple(row for _ in range(N_ZONES)),
        move_count=counts,
        shot_count=counts,
        goal_count=counts,
        n_matches=4,
        match_ids=("m",),
        n_excluded=0,
        coverage=CoverageSummary(complete=4, partial=0, missing=0, unknown=0, total=4),
    )


def test_surface_labels_attack_right_and_does_not_refit(tmp_path, monkeypatch) -> None:
    pytest.importorskip("matplotlib")

    def _refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("plot_xt_surface must not refit")

    monkeypatch.setattr("lpf.analytics.fit_xt_surface", _refuse)
    monkeypatch.chdir(tmp_path)
    surface = _surface()
    result = plot_xt_surface(surface)
    try:
        labels = [text for text in result["figure"].axes[0].texts if text.get_gid() == "xt-cell"]
        assert len(labels) == 192
        assert result["n_labels"] == 192
        drawn = sorted(text.get_text() for text in labels)
        expected = sorted(format_published(value) for value in surface.xt)
        assert drawn == expected
        assert all(text.get_text().count(".") == 1 and len(text.get_text().split(".")[-1]) == 3 for text in labels if not text.get_text().startswith("-"))
        xs = [text.get_position()[0] for text in labels]
        assert min(xs) < 20
        assert max(xs) > 100
        low_y_cell = next(text for text in labels if text.get_text() == "0.000")
        assert low_y_cell.get_position()[1] > 60
        ax = result["figure"].axes[0]
        mesh = ax.collections[-1]
        assert to_hex(mesh.get_cmap()(1.0)).lower() == XT_SURFACE_GREEN.lower()
        markings = [
            artist
            for artist in (*ax.lines, *ax.patches, *ax.collections)
            if artist is not mesh and artist.get_zorder() > mesh.get_zorder()
        ]
        assert markings
        footer = " ".join(text.get_text() for text in result["figure"].texts)
        assert LEAGUE_NAME in footer
        assert "4 partidos" in footer
        assert "16 × 12" in footer
        assert not list(tmp_path.glob("*.png"))
    finally:
        plt.close(result["figure"])


def test_surface_accepts_anio_without_drawing_it() -> None:
    result = plot_xt_surface(_surface(), anio=2026)
    try:
        footer = " ".join(text.get_text() for text in result["figure"].texts)
        assert "2026" not in footer
        assert "does not accept anio" not in footer
    finally:
        plt.close(result["figure"])


def test_surface_rejects_club_selector() -> None:
    with pytest.raises(ValueError, match="scope"):
        plot_xt_surface(_surface(), equipo="home-fc")
