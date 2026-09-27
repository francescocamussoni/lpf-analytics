"""Smoke test for the expected-threat surface."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex

from lpf.analytics.models.xt import N_ZONES, ThreatChain, format_published
from lpf.analytics.viz.style import XT_SURFACE_GREEN
from lpf.analytics.viz.xt import plot_xt_surface
from lpf.core.coverage import CoverageSummary


def _chain() -> ThreatChain:
    xt = tuple(index / 1000.0 for index in range(N_ZONES))
    zeros = tuple(0.0 for _ in range(N_ZONES))
    eye = tuple(tuple(1.0 if i == j else 0.0 for j in range(N_ZONES)) for i in range(N_ZONES))
    return ThreatChain(
        xt=xt,
        g=zeros,
        n_actions=tuple(1 for _ in range(N_ZONES)),
        A=eye,
        xg_source="fallback",
        xg_fingerprint="",
        n_matches=4,
        match_ids=("m",),
        n_excluded=0,
        coverage=CoverageSummary(complete=4, partial=0, missing=0, unknown=0, total=4),
    )


def test_surface_labels_attack_right_and_does_not_write(tmp_path, monkeypatch) -> None:
    pytest.importorskip("matplotlib")
    monkeypatch.chdir(tmp_path)
    result = plot_xt_surface(_chain())
    try:
        labels = [text for text in result["figure"].axes[0].texts if text.get_gid() == "xt-cell"]
        assert len(labels) == 192
        chain = _chain()
        drawn = sorted(text.get_text() for text in labels)
        expected = sorted(format_published(value) for value in chain.xt)
        assert drawn == expected
        xs = [text.get_position()[0] for text in labels]
        assert min(xs) < 20
        assert max(xs) > 100
        mesh = result["figure"].axes[0].collections[-1]
        assert to_hex(mesh.get_cmap()(1.0)).lower() == XT_SURFACE_GREEN.lower()
        assert to_hex(mesh.get_cmap()(1.0)).lower() not in {
            "#1f77b4",
            "#d62728",
            "#2ca02c",
            "#ff7f0e",
        }
        assert not list(tmp_path.glob("*.png"))
    finally:
        plt.close(result["figure"])


def test_surface_rejects_club_selector() -> None:
    with pytest.raises(ValueError, match="scope"):
        plot_xt_surface(_chain(), equipo="home-fc")
