"""analyze_radar_player contract."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.types import PlayerRadarResultDict, PlayerRadarStatsDict


@pytest.fixture(autouse=True)
def setup_config(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_eligible_for_tournament_covers_fixture_field_players():
    from lpf.analytics.analysis.player_radar import PlayerRadarAnalyzer

    loader = DataLoader.get_instance()
    coverage = loader.summarize_coverage(torneo="player-radar-torneo")
    rows = PlayerRadarAnalyzer().eligible_for_tournament(
        torneo="player-radar-torneo",
        coverage=coverage,
    )
    assert rows
    groups = {row["position_group"] for row in rows}
    assert "delantero" in groups
    assert all(row["minutes"] >= 400 for row in rows)
    club = PlayerRadarAnalyzer().eligible_for_club(
        equipo="home-fc",
        torneo="player-radar-torneo",
        coverage=coverage,
    )
    club_ids = {(row["equipo"], row["jugador_id"]) for row in club}
    all_ids = {(row["equipo"], row["jugador_id"]) for row in rows}
    assert club_ids <= all_ids


def test_analyze_radar_player_schema():
    stats = lpf.analytics.analyze_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    for key in PlayerRadarStatsDict.__annotations__:
        assert key in stats
    assert stats["scope"] == "player-tournament"
    assert stats["axes"]
    for axis in stats["axes"]:
        assert axis["unit"] in {"per90", "pct", "rate"}
        assert 0 <= axis["percentile"] <= 100
        assert axis["cohort_max"] >= axis["cohort_min"]
        assert len(axis["peers"]) == stats["cohort_size"]
        assert max(axis["peers"]) == axis["cohort_max"]
        assert min(axis["peers"]) == axis["cohort_min"]


def test_plot_reuses_stats_axes():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    stats = lpf.analytics.analyze_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    viz = lpf.analytics.plot_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    assert viz["axes"] == stats["axes"]
    assert "figure" in viz
    plt.close(viz["figure"])
    assert set(PlayerRadarResultDict.__annotations__) >= set(
        PlayerRadarStatsDict.__annotations__
    )
