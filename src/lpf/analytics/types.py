"""TypedDict definitions for analysis return values."""

from __future__ import annotations

from typing import TypedDict

from lpf.core.coverage import CoverageSummary


class ShotStatsDict(TypedDict):
    """Statistics returned by ``plot_shots``."""

    total_shots: int
    on_target: int
    goals: int
    xg_sum: float
    xg_per_shot: float
    shots_by_body_part: dict[str, int]
    scope: str
    jugador_id: str | None
    jugador_name: str | None
    coverage: CoverageSummary


class PassStatsDict(TypedDict):
    """Statistics returned by ``plot_passes``."""

    total_passes: int
    completed: int
    completion_rate: float
    avg_length_yards: float
    progressive_passes: int
    jugador_id: str | None
    jugador_name: str | None
    coverage: CoverageSummary


class NetworkStatsDict(TypedDict):
    """Statistics returned by ``plot_pass_network``."""

    nodes: list[str]
    top_connections: list[tuple[str, str, int]]
    betweenness_centrality: dict[str, float]
    matches_aggregated: int
    coverage: CoverageSummary


class HeatmapStatsDict(TypedDict):
    """Statistics returned by ``plot_pass_heatmap``."""

    total_passes: int
    peak_zone_x: float
    peak_zone_y: float
    scope: str
    coverage: CoverageSummary


class XGModelMetricsDict(TypedDict):
    """Metrics returned by ``fit_xg_model``."""

    auc_roc: float
    brier_score: float
    feature_importances: dict[str, float]
    n_shots_train: int
    n_shots_test: int
    coverage: CoverageSummary


class RadarStatsDict(TypedDict):
    """Statistics returned by ``plot_radar``."""

    metrics: dict[str, dict[str, float]]
    metric_names: list[str]
    torneo: str
    coverage: CoverageSummary
