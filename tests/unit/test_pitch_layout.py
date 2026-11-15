"""Figure geometry for the three pitch layouts."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from lpf.analytics.viz.pitch import make_pitch
from lpf.analytics.viz.pitch_layout import (
    ChainPitchLayout,
    Gutter,
    HeatmapPitchLayout,
    StandardPitchLayout,
)

_STANDARD_GUTTER = Gutter(-7.5, 112.5, 34.0)


def _xlim(pitch_call) -> tuple[float, float]:
    fig, ax = plt.subplots()
    pitch_call.draw(ax=ax)
    limits = ax.get_xlim()
    plt.close(fig)
    return limits


def test_standard_layout_gutter_comes_from_the_eight_metre_pad() -> None:
    frame = StandardPitchLayout().build()
    assert frame.ax_panel is None
    assert frame.gutter == _STANDARD_GUTTER
    assert frame.ax_pitch.get_xlim() == _xlim(make_pitch())
    assert frame.figure.get_size_inches() == pytest.approx((10.5, 9.5))
    plt.close(frame.figure)


def test_heatmap_layout_keeps_the_standard_gutter_on_a_wider_pad() -> None:
    plain = HeatmapPitchLayout(panel=False).build()
    assert plain.ax_panel is None
    assert plain.gutter == _STANDARD_GUTTER
    assert plain.ax_pitch.get_xlim() == _xlim(
        make_pitch(pad_left=18.0, pad_right=14.0, line_zorder=5, line_alpha=0.95)
    )
    plt.close(plain.figure)

    panel = HeatmapPitchLayout(panel=True).build()
    assert panel.ax_panel is not None
    assert panel.gutter == _STANDARD_GUTTER
    assert panel.figure.get_size_inches() == pytest.approx((13.8, 9.5))
    plt.close(panel.figure)


def test_chain_layout_has_a_panel_and_no_gutter() -> None:
    frame = ChainPitchLayout().build()
    assert frame.ax_panel is not None
    assert frame.gutter is None
    assert frame.figure.get_size_inches() == pytest.approx((12.5, 7.8))
    assert frame.ax_pitch.get_xlim() == _xlim(
        make_pitch(
            pad_left=1.0,
            pad_right=1.0,
            pad_top=0.3,
            pad_bottom=0.3,
            line_zorder=2,
        )
    )
    plt.close(frame.figure)
