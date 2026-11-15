"""Pitch constructor pads and attacking-frame orientation."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.viz.pitch import make_pitch, plot_x, plot_y


def test_plot_x_mirrors_home_only() -> None:
    assert plot_x(10.0, venue="away") == 10.0
    assert plot_x(10.0, venue="home") == PITCH_LENGTH - 10.0


def test_plot_y_mirrors_the_side_attacking_right() -> None:
    assert plot_y(20.0, venue="home") == 20.0
    assert plot_y(20.0, venue="away") == PITCH_WIDTH - 20.0


def test_make_pitch_default_matches_explicit_standard_pads() -> None:
    fig_a, ax_a = plt.subplots()
    fig_b, ax_b = plt.subplots()
    make_pitch().draw(ax=ax_a)
    make_pitch(pad_left=8.0, pad_right=8.0, pad_top=0.5, pad_bottom=0.5, line_alpha=0.85).draw(
        ax=ax_b
    )
    assert ax_a.get_xlim() == ax_b.get_xlim()
    assert ax_a.get_ylim() == ax_b.get_ylim()
    plt.close(fig_a)
    plt.close(fig_b)


def test_make_pitch_heatmap_pads_widen_the_x_limits() -> None:
    fig_std, ax_std = plt.subplots()
    fig_heat, ax_heat = plt.subplots()
    make_pitch().draw(ax=ax_std)
    make_pitch(pad_left=18.0, pad_right=14.0, line_zorder=5, line_alpha=0.95).draw(ax=ax_heat)
    assert ax_heat.get_xlim()[0] < ax_std.get_xlim()[0]
    assert ax_heat.get_xlim()[1] > ax_std.get_xlim()[1]
    plt.close(fig_std)
    plt.close(fig_heat)
