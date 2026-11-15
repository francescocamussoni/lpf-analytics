"""TypedDict schema completeness checks (quickstart Scenario 9)."""

from __future__ import annotations

from typing import get_type_hints

from lpf.analytics.types import (
    HeatmapStatsDict,
    NetworkStatsDict,
    PassStatsDict,
    PlayerRadarStatsDict,
    RadarStatsDict,
    ShotStatsDict,
    XGModelMetricsDict,
)
from lpf.core.coverage import CoverageSummary

_STATS_DICTS = (
    ShotStatsDict,
    PassStatsDict,
    NetworkStatsDict,
    HeatmapStatsDict,
    XGModelMetricsDict,
    RadarStatsDict,
    PlayerRadarStatsDict,
)


def test_shot_stats_dict_schema():
    assert set(ShotStatsDict.__annotations__) == {
        "total_shots",
        "on_target",
        "goals",
        "xg_sum",
        "xg_per_shot",
        "shots_by_body_part",
        "scope",
        "jugador_id",
        "jugador_name",
        "coverage",
    }


def test_pass_stats_dict_schema():
    assert set(PassStatsDict.__annotations__) == {
        "total_passes",
        "completed",
        "completion_rate",
        "avg_length_m",
        "progressive_passes",
        "jugador_id",
        "jugador_name",
        "coverage",
    }


def test_network_stats_dict_schema():
    assert set(NetworkStatsDict.__annotations__) == {
        "nodes",
        "top_connections",
        "betweenness_centrality",
        "centralisation_index",
        "matches_aggregated",
        "coverage",
    }


def test_heatmap_stats_dict_schema():
    assert set(HeatmapStatsDict.__annotations__) == {
        "total_passes",
        "peak_zone_x",
        "peak_zone_y",
        "scope",
        "coverage",
    }


def test_xg_model_metrics_dict_schema():
    assert set(XGModelMetricsDict.__annotations__) == {
        "auc_roc",
        "brier_score",
        "feature_importances",
        "n_shots_train",
        "n_shots_test",
        "coverage",
    }


def test_radar_stats_dict_schema():
    assert set(RadarStatsDict.__annotations__) == {
        "metrics",
        "metric_names",
        "torneo",
        "coverage",
    }


def test_player_radar_stats_dict_schema():
    assert set(PlayerRadarStatsDict.__annotations__) == {
        "scope",
        "anio",
        "torneo",
        "equipo",
        "jugador_id",
        "jugador_name",
        "position_group",
        "position_label",
        "minutes",
        "nineties",
        "appearances",
        "cohort_size",
        "muestra_chica",
        "coverage",
        "cobertura_incompleta",
        "axes",
    }


def test_coverage_key_is_coverage_summary_on_all_stats_dicts():
    for stats_dict in _STATS_DICTS:
        hints = get_type_hints(stats_dict)
        assert hints["coverage"] is CoverageSummary, stats_dict.__name__
