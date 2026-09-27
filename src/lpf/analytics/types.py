"""TypedDict definitions for analysis return values."""

from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypedDict

from lpf.core.coverage import CoverageSummary

if TYPE_CHECKING:
    from matplotlib.figure import Figure


class ShotStatsDict(TypedDict):
    """Statistics returned by ``analyze_shots``."""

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
    """Statistics returned by ``analyze_passes``."""

    total_passes: int
    completed: int
    completion_rate: float
    avg_length_yards: float
    progressive_passes: int
    jugador_id: str | None
    jugador_name: str | None
    coverage: CoverageSummary


class NetworkStatsDict(TypedDict):
    """Statistics returned by ``analyze_pass_network``."""

    nodes: list[str]
    top_connections: list[tuple[str, str, int]]
    betweenness_centrality: dict[str, float]
    centralisation_index: float
    matches_aggregated: int
    coverage: CoverageSummary


class HeatmapStatsDict(TypedDict):
    """Statistics returned by ``analyze_pass_heatmap``."""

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


class PlusMinusFitMetricsDict(TypedDict):
    """Metrics returned by ``fit_plus_minus``."""

    n_matches: int
    n_segments: int
    n_players: int
    n_excluded_incomplete: int
    lambda_: float
    lambda_search: str
    lambda_domain: tuple[float, float]
    val_quadratic_loss: float | None
    paper_lambda_loss: float | None
    home_advantage: float
    coverage: CoverageSummary


class PlusMinusPlayerDict(TypedDict):
    """Row returned by ``analyze_plus_minus_player``."""

    jugador_id: str
    jugador_name: str
    rating: float
    minutes: float
    publicable: bool
    scope: str
    lambda_: float
    coverage: CoverageSummary


class PlusMinusRankingRowDict(TypedDict):
    """One publicable player in ``analyze_plus_minus_ranking``."""

    jugador_id: str
    jugador_name: str
    rating: float
    minutes: float


class PlusMinusRankingDict(TypedDict):
    """Table returned by ``analyze_plus_minus_ranking``."""

    scope: str
    n_publicable: int
    rows: list[PlusMinusRankingRowDict]
    coverage: CoverageSummary


class RadarStatsDict(TypedDict):
    """Statistics returned by ``analyze_radar``."""

    metrics: dict[str, dict[str, float]]
    metric_names: list[str]
    torneo: str
    coverage: CoverageSummary


class RadarAxisDict(TypedDict):
    """One spoke of a player radar."""

    key: str
    label: str
    value: float
    unit: str
    percentile: int
    inverted: bool
    cohort_mean: float
    cohort_min: float
    cohort_max: float
    peers: list[float]


class PlayerRadarStatsDict(TypedDict):
    """Statistics returned by ``analyze_radar_player``."""

    scope: str
    torneo: str
    equipo: str
    jugador_id: str
    jugador_name: str
    position_group: str
    position_label: str
    minutes: float
    nineties: float
    appearances: int
    cohort_size: int
    muestra_chica: bool
    coverage: CoverageSummary
    cobertura_incompleta: bool
    axes: list[RadarAxisDict]


class PlayerRadarResultDict(PlayerRadarStatsDict):
    """Return value of ``plot_radar_player``."""

    figure: Figure


class ShotMapScoresDict(TypedDict):
    """Official match score from the delivery document (``s/d`` when missing)."""

    score_home: int | None
    score_away: int | None


class ShotMapResultDict(TypedDict):
    """Return value of ``ShotMap.vs_rival`` / ``ShotMap.player``."""

    figure: Figure
    scope: str
    legend: dict[str, tuple[int, int] | int]
    sin_ubicacion: int
    coverage: CoverageSummary
    scores: ShotMapScoresDict
    total_shots: NotRequired[int]
    total_shots_home: NotRequired[int]
    total_shots_away: NotRequired[int]
    cobertura_incompleta: NotRequired[bool]
    jugador_id: NotRequired[str]
    jugador_name: NotRequired[str]


class PassMapResultDict(TypedDict):
    """Return value of ``PassMap.player`` / ``plot_pass_map_player``."""

    figure: Figure
    scope: str
    legend: dict[str, int]
    total_passes: int
    sin_ubicacion: int
    coverage: CoverageSummary
    cobertura_incompleta: bool
    jugador_id: str
    jugador_name: str


class PassNetworkResultDict(TypedDict):
    """Return value of ``PassNetwork`` / ``plot_pass_network``."""

    figure: Figure
    scope: str
    umbral: int
    total_passes: int
    n_edges: int
    n_nodes: int
    centralisation_index: float
    sin_ubicacion: int
    coverage: CoverageSummary
    cobertura_incompleta: bool


class PassHeatmapResultDict(TypedDict):
    """Return value of ``PassHeatmap`` / ``plot_pass_heatmap``."""

    figure: Figure
    scope: str
    kind: str
    bins_x: int
    bins_y: int
    total_passes: int
    matches_aggregated: int
    sin_ubicacion: int
    coverage: CoverageSummary
    cobertura_incompleta: bool


class XTFitMetricsDict(TypedDict):
    """Metrics returned by ``fit_xt_chain``."""

    n_matches: int
    n_excluded: int
    n_passes: int
    n_shots: int
    n_losses: int
    xg_source: str
    bins_x: int
    bins_y: int
    coverage: CoverageSummary


class XTPlayerDict(TypedDict):
    """Contribution of one player. ``total`` and ``average`` stay unrounded."""

    jugador_id: str
    jugador_name: str
    total: float
    average: float
    matches: int
    total_published: str
    average_published: str
    scope: str
    torneo: str
    equipo: str
    partido: str | None
    coverage: CoverageSummary
    xg_source: str


class XTRankingRowDict(TypedDict):
    """One on-pitch player. ``value`` is the sum (match) or the average (tournament)."""

    jugador_id: str
    jugador_name: str
    total: float
    matches: int
    average: float
    value: float
    value_published: str


class XTRankingDict(TypedDict):
    """Table returned by ``analyze_xt_ranking``."""

    scope: str
    torneo: str
    equipo: str
    partido: str | None
    rows: list[XTRankingRowDict]
    coverage: CoverageSummary


class XTSurfaceResultDict(TypedDict):
    """Return value of ``plot_xt_surface``."""

    figure: Figure
    bins_x: int
    bins_y: int
    n_matches: int
    n_labels: int


class XTActionsResultDict(TypedDict):
    """Return value of ``plot_xt_actions``."""

    figure: Figure
    scope: str
    footer: str
    published: str
    coverage: CoverageSummary
    cobertura_incompleta: bool
    n_passes: int
    n_shots: int
    jugador_id: NotRequired[str | None]
    jugador_name: NotRequired[str | None]


class XTRankingPlotResultDict(TypedDict):
    """Return value of ``plot_xt_ranking``."""

    figure: Figure
    scope: str
    labels: list[str]
    coverage: CoverageSummary
    cobertura_incompleta: bool
