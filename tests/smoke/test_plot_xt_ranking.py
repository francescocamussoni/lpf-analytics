"""Smoke test for expected-threat ranking bars."""

from __future__ import annotations

import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.viz.style import XT_ZERO

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


def test_bars_match_ranking_rows(tmp_path: Path) -> None:
    pytest.importorskip("matplotlib")
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    PlayerRegistry.get_instance()._cache.clear()
    chain, _metrics = lpf.analytics.fit_xt_chain()
    table = lpf.analytics.analyze_xt_ranking(
        chain, "home-fc", torneo="xt-torneo", partido="xt_match_001"
    )
    figure = lpf.analytics.plot_xt_ranking(
        chain,
        "home-fc",
        torneo="xt-torneo",
        rival="away-fc",
        fecha="2026-05-01",
    )
    try:
        assert figure["labels"] == [row["value_published"] for row in table["rows"]]
        texts = [text.get_text().strip() for text in figure["figure"].axes[0].texts]
        for label in figure["labels"]:
            assert label in texts
        zero = next(row for row in table["rows"] if row["jugador_id"] == "xt-h03")
        bar = next(
            patch
            for patch in figure["figure"].axes[0].patches
            if patch.get_gid() == zero["jugador_id"]
        )
        assert to_hex(bar.get_facecolor()).lower() == XT_ZERO.lower()
    finally:
        plt.close(figure["figure"])
