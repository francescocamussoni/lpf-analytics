"""Smoke test for the tournament rating bars."""

from __future__ import annotations

import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest

from lpf import analytics
from lpf.analytics.data.loader import DataLoader

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


@pytest.fixture
def xt_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    return tmp_path


def test_bars_match_the_rating_table(xt_root: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pytest.importorskip("matplotlib")
    surface, _metrics = analytics.fit_xt_surface()
    calls = {"n": 0}
    real = analytics.fit_xt_surface

    def _spy(*args: object, **kwargs: object) -> object:
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(analytics, "fit_xt_surface", _spy)
    monkeypatch.chdir(tmp_path)
    table = analytics.analyze_xt_rating(surface, torneo="xt-torneo")
    result = analytics.plot_xt_bars(surface, torneo="xt-torneo")
    try:
        assert calls["n"] == 0
        labels = [
            text.get_text()
            for text in result["figure"].axes[0].texts
            if text.get_gid() == "xt-bar"
        ]
        assert labels == [row["rating_published"] for row in table["rows"]]
        assert result["labels"] == labels
        assert result["n_players"] == table["n_players"]
        footer = result["footer"]
        assert "xt-torneo" in footer
        assert "400" in footer
        assert str(table["n_players"]) in footer
        assert not list(tmp_path.glob("*.png"))
    finally:
        plt.close(result["figure"])
