"""Pitch plots no longer reach into shot_map for shared chrome."""

from __future__ import annotations

from pathlib import Path

_VIZ = Path(__file__).resolve().parents[2] / "src" / "lpf" / "analytics" / "viz"
_DETACHED = (
    "pass_map.py",
    "pass_network.py",
    "pass_heatmap.py",
    "hbar.py",
    "action_xt.py",
    "final_third_entries.py",
)


def test_pitch_modules_do_not_import_shot_map() -> None:
    for name in _DETACHED:
        source = (_VIZ / name).read_text(encoding="utf-8")
        assert "lpf.analytics.viz.shot_map" not in source, name


def test_old_pitch_factories_are_gone() -> None:
    shot = (_VIZ / "shot_map.py").read_text(encoding="utf-8")
    heat = (_VIZ / "pass_heatmap.py").read_text(encoding="utf-8")
    chain = (_VIZ / "action_xt.py").read_text(encoding="utf-8")
    assert "_new_shot_map_axes" not in shot
    assert "_heatmap_pitch" not in heat
    assert "_new_pass_heatmap_axes" not in heat
    assert "_chain_pitch" not in chain
    assert "_new_chain_axes" not in chain
