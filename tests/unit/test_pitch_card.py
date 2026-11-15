"""PitchCard slot rules and sideline placement."""

from __future__ import annotations

import ast
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from lpf.analytics.viz.pitch_card import PitchCard, Sideline, ZoneTarget
from lpf.analytics.viz.pitch_layout import (
    ChainPitchLayout,
    HeatmapPitchLayout,
    StandardPitchLayout,
)


class Probe:
    def __init__(self, name: str, order: list[str]) -> None:
        self.name = name
        self.order = order

    def render(self, target: ZoneTarget) -> None:
        self.order.append(self.name)


def _card(order: list[str], layout: object | None = None) -> PitchCard:
    card = PitchCard(layout or StandardPitchLayout())
    return (
        card.title(Probe("title", order))
        .content(Probe("content", order))
        .foot(Probe("foot", order))
    )


def test_draw_order_is_content_sides_title_foot_panel() -> None:
    order: list[str] = []
    card = _card(order, HeatmapPitchLayout(panel=True))
    card.side_left(Probe("side_left", order))
    card.side_right(Probe("side_right", order))
    card.panel(Probe("panel", order))
    fig = card.figure()
    assert order == ["content", "side_left", "side_right", "title", "foot", "panel"]
    plt.close(fig)


def test_sideline_forwards_zorder_and_clip_on_only_when_set() -> None:
    fig, ax = plt.subplots()
    Sideline("Local", zorder=6, clip_on=True).render(
        ZoneTarget(ax=ax, x=0.0, y=34.0, rotation=90)
    )
    Sideline("Visita").render(ZoneTarget(ax=ax, x=105.0, y=34.0, rotation=270))
    texts = {text.get_text(): text for text in ax.texts}
    assert texts["Local"].get_zorder() == 6
    assert texts["Local"].get_clip_on() is True
    assert texts["Visita"].get_clip_on() is False
    assert texts["Visita"].get_zorder() != 6
    plt.close(fig)


def test_sideline_lands_on_the_layout_gutter() -> None:
    order: list[str] = []
    fig = (
        _card(order)
        .side_left(Sideline("Local"))
        .side_right(Sideline("Visita"))
        .figure()
    )
    found = {
        text.get_text(): (text.get_position(), text.get_rotation())
        for ax in fig.axes
        for text in ax.texts
    }
    assert found["Local"][0] == pytest.approx((-7.5, 34.0))
    assert found["Local"][1] == pytest.approx(90)
    assert found["Visita"][0] == pytest.approx((112.5, 34.0))
    assert found["Visita"][1] == pytest.approx(270)
    plt.close(fig)


def test_missing_zones_are_named_in_order() -> None:
    card = PitchCard(StandardPitchLayout()).content(Probe("content", []))
    with pytest.raises(ValueError, match="PitchCard is missing title, foot"):
        card.figure()


def test_one_side_is_rejected() -> None:
    card = _card([]).side_left(Sideline("solo"))
    with pytest.raises(
        ValueError, match="PitchCard side_left and side_right are set together"
    ):
        card.figure()


def test_sides_on_the_chain_are_rejected() -> None:
    order: list[str] = []
    card = (
        _card(order, ChainPitchLayout())
        .panel(Probe("panel", order))
        .side_left(Sideline("a"))
        .side_right(Sideline("b"))
    )
    with pytest.raises(ValueError, match="PitchCard sides need a gutter"):
        card.figure()


def test_panel_must_match_the_layout() -> None:
    with pytest.raises(ValueError, match="PitchCard panel does not match the layout"):
        _card([]).panel(Probe("panel", [])).figure()
    with pytest.raises(ValueError, match="PitchCard panel does not match the layout"):
        _card([], HeatmapPitchLayout(panel=True)).figure()


def test_a_slot_cannot_be_set_twice_or_after_build() -> None:
    card = _card([])
    with pytest.raises(ValueError, match="PitchCard.title was already set"):
        card.title(Probe("title", []))
    fig = card.figure()
    with pytest.raises(ValueError, match="PitchCard.figure\\(\\) was already called"):
        card.figure()
    with pytest.raises(ValueError, match="PitchCard is already built"):
        card.foot(Probe("foot", []))
    plt.close(fig)


def test_shot_map_draws_through_sideline() -> None:
    import ast
    from pathlib import Path

    source = Path("src/lpf/analytics/viz/shot_map.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []


def test_pass_map_does_not_import_shot_map_or_hardcode_the_gutter() -> None:
    import ast
    from pathlib import Path

    source = Path("src/lpf/analytics/viz/pass_map.py").read_text(encoding="utf-8")
    assert "lpf.analytics.viz.shot_map" not in source
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []


def test_pass_network_does_not_import_shot_map_or_hardcode_the_gutter() -> None:
    import ast
    from pathlib import Path

    source = Path("src/lpf/analytics/viz/pass_network.py").read_text(encoding="utf-8")
    assert "lpf.analytics.viz.shot_map" not in source
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []


def test_pass_heatmap_does_not_build_its_own_pitch() -> None:
    source = Path("src/lpf/analytics/viz/pass_heatmap.py").read_text(encoding="utf-8")
    assert "_heatmap_pitch" not in source
    assert "_new_pass_heatmap_axes" not in source
    assert "lpf.analytics.viz.shot_map" not in source
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []


def test_action_chain_does_not_build_its_own_pitch() -> None:
    source = Path("src/lpf/analytics/viz/action_xt.py").read_text(encoding="utf-8")
    assert "_chain_pitch" not in source
    assert "_new_chain_axes" not in source
    assert "lpf.analytics.viz.shot_map" not in source
