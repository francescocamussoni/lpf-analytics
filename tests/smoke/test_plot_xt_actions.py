"""Smoke test for expected-threat action arrows and shot marks."""

from __future__ import annotations

import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex
from matplotlib.markers import MarkerStyle
from matplotlib.patches import FancyArrowPatch

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.models.xt import N_ZONES, ThreatChain
from lpf.analytics.viz.style import COVERAGE_INCOMPLETE_LABEL, XT_ZERO
from lpf.core.coverage import CoverageSummary

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


def _zero_chain() -> ThreatChain:
    zeros = tuple(0.0 for _ in range(N_ZONES))
    eye = tuple(tuple(1.0 if i == j else 0.0 for j in range(N_ZONES)) for i in range(N_ZONES))
    return ThreatChain(
        xt=zeros,
        g=zeros,
        n_actions=tuple(0 for _ in range(N_ZONES)),
        A=eye,
        xg_source="fallback",
        xg_fingerprint="",
        n_matches=1,
        match_ids=("xt_match_001",),
        n_excluded=1,
        coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
    )


def _configure(tmp_path: Path) -> None:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    PlayerRegistry.get_instance()._cache.clear()


def test_actions_arrow_diamond_orientation_and_footer(tmp_path: Path) -> None:
    pytest.importorskip("matplotlib")
    _configure(tmp_path)
    chain = _zero_chain()
    fixture = lpf.analytics.plot_xt_actions(
        chain,
        "home-fc",
        torneo="xt-torneo",
        rival="away-fc",
        fecha="2026-05-01",
        jugador="xt-h01",
    )
    query = lpf.analytics.analyze_xt_player(
        chain,
        "home-fc",
        "xt-h01",
        torneo="xt-torneo",
        partido="xt_match_001",
    )
    try:
        ax = fixture["figure"].axes[0]
        arrows = [patch for patch in ax.patches if isinstance(patch, FancyArrowPatch)]
        assert arrows
        assert arrows[0].get_gid() == "xt-pass"
        start, end = arrows[0]._posA_posB
        assert end[0] < start[0]
        assert to_hex(arrows[0].get_edgecolor()).lower() == XT_ZERO.lower()
        shots = [coll for coll in ax.collections if coll.get_gid() == "xt-shot"]
        assert shots == []
        assert fixture["published"] == query["total_published"]
        assert query["total_published"] in fixture["footer"]
    finally:
        plt.close(fixture["figure"])

    tournament = lpf.analytics.plot_xt_actions(
        chain, "home-fc", torneo="xt-torneo", jugador="xt-h01"
    )
    both = lpf.analytics.plot_xt_actions(
        chain,
        "home-fc",
        torneo="xt-torneo",
        rival="away-fc",
        fecha="2026-05-01",
    )
    try:
        arrow = next(
            patch
            for patch in tournament["figure"].axes[0].patches
            if isinstance(patch, FancyArrowPatch)
        )
        start, end = arrow._posA_posB
        assert end[0] > start[0]
        shot_colls = [coll for coll in both["figure"].axes[0].collections if coll.get_gid() == "xt-shot"]
        assert shot_colls
        diamond = MarkerStyle("D").get_path()
        assert shot_colls[0].get_paths()[0].vertices.shape == diamond.vertices.shape
        texts = [text.get_text() for text in both["figure"].texts]
        assert not any(token in "".join(texts) for token in ("*",))
    finally:
        plt.close(tournament["figure"])
        plt.close(both["figure"])


def test_incomplete_fixture_is_stamped(tmp_path: Path) -> None:
    _configure(tmp_path)
    result = lpf.analytics.plot_xt_actions(
        _zero_chain(),
        "home-fc",
        torneo="xt-torneo",
        rival="away-fc",
        fecha="2026-05-08",
    )
    try:
        assert result["cobertura_incompleta"] is True
        texts = [text.get_text() for text in result["figure"].texts]
        assert COVERAGE_INCOMPLETE_LABEL in texts
    finally:
        plt.close(result["figure"])


def test_rival_without_fecha_is_rejected(tmp_path: Path) -> None:
    _configure(tmp_path)
    with pytest.raises(ValueError, match="scope"):
        lpf.analytics.plot_xt_actions(
            _zero_chain(),
            "home-fc",
            torneo="xt-torneo",
            rival="away-fc",
        )
