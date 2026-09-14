"""Smoke tests for plot_shots."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def setup_config(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()
    plt.close("all")


def test_plot_shots_team_scope():
    fig, stats = lpf.analytics.plot_shots(equipo="home-team")
    assert fig is not None
    assert stats["total_shots"] >= 0
    assert stats["scope"] == "team"
    assert stats["jugador_id"] is None
    assert stats["jugador_name"] is None
    assert stats["xg_sum"] >= 0.0
    plt.close(fig)


def test_plot_shots_tournament_scope():
    fig, stats = lpf.analytics.plot_shots(
        equipo="home-team",
        torneo="test-torneo",
    )
    assert fig is not None
    assert stats["scope"] == "tournament"
    assert stats["total_shots"] >= 0
    plt.close(fig)


def test_plot_shots_match_scope():
    fig, stats = lpf.analytics.plot_shots(
        equipo="home-team",
        torneo="test-torneo",
        partido="test_match_001",
        xg_model=None,
    )
    assert fig is not None
    assert stats["scope"] == "match"
    assert stats["total_shots"] == 2
    assert stats["goals"] == 1
    plt.close(fig)


def test_plot_shots_unknown_equipo_raises():
    with pytest.raises(FileNotFoundError, match="Unknown equipo"):
        lpf.analytics.plot_shots(equipo="nonexistent-fc")


def test_plot_shots_player_scope_by_id():
    fig, stats = lpf.analytics.plot_shots(
        equipo="home-team",
        torneo="test-torneo",
        partido="test_match_001",
        jugador="player-home-004",
    )
    assert stats["scope"] == "player-match"
    assert stats["jugador_id"] == "player-home-004"
    assert stats["total_shots"] == 1
    assert stats["goals"] == 1
    plt.close(fig)


def _legend_labels(fig) -> list[str]:
    from matplotlib.legend import Legend

    labels: list[str] = []
    for ax in fig.axes:
        for child in ax.get_children():
            if isinstance(child, Legend):
                labels.extend(text.get_text() for text in child.get_texts())
    return labels


def test_plot_shots_match_labels_use_names_and_date():
    fig, stats = lpf.analytics.plot_shots(
        equipo="home-team",
        torneo="test-torneo",
        partido="test_match_001",
        incluir_rival=True,
    )
    assert stats["scope"] == "match"
    title = fig.axes[0].get_title()
    assert "test_match_001" not in title
    assert "partido" not in title.lower()
    assert "Home Team vs Away Team" in title
    assert "1 ene 2026" in title
    assert "Test Torneo" in title
    labels = _legend_labels(fig)
    joined = " ".join(labels)
    assert "← rival" not in joined
    assert any("Home Team" in label for label in labels)
    plt.close(fig)
