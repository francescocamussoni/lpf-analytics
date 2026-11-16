"""TypedDict definitions for analysis return values."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict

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
    avg_length_m: float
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
    params: dict[str, float | int]
    search_brier: float
    n_trials: int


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
    anio: int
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
    """Metrics returned by ``fit_xt_surface``."""

    n_matches: int
    n_excluded: int
    n_passes: int
    n_carries: int
    n_shots: int
    n_goals: int
    bins_x: int
    bins_y: int
    iterations: int
    open_play: bool
    coverage: CoverageSummary


class XTRatingRowDict(TypedDict):
    """One player above 400 minutes. ``rating`` and ``xt_added`` stay unrounded."""

    jugador_id: str
    jugador_name: str
    minutes: float
    possession: float
    xt_added: float
    rating: float
    xt_added_published: str
    rating_published: str


class XTRatingDict(TypedDict):
    """Table returned by ``analyze_xt_rating``."""

    torneo: str
    equipo: str | None
    n_players: int
    minutes_threshold: float
    rows: list[XTRatingRowDict]


class XTSurfaceResultDict(TypedDict):
    """Return value of ``plot_xt_surface``."""

    figure: Figure
    bins_x: int
    bins_y: int
    n_matches: int
    n_labels: int


class XTBarsResultDict(TypedDict):
    """Return value of ``plot_xt_bars``."""

    figure: Figure
    torneo: str
    n_players: int
    footer: str
    labels: list[str]


class ActionXTFitMetricsDict(TypedDict):
    """Metrics returned by ``fit_action_xt``."""

    n_matches: int
    n_excluded: int
    n_chains: int
    n_actions: int
    winner: str
    xg_source: str
    importance: list[dict[str, float | str]]
    holdout: dict[str, float]
    coverage: CoverageSummary


class ActionXTChainRowDict(TypedDict):
    """One ranked possession chain."""

    chain_id: str
    match_id: str
    torneo: str
    team_id: str
    start_minute: int
    danger: float
    danger_published: str
    shot_end: bool
    goal_end: bool
    player_ids: list[str]


class ActionXTChainsResultDict(TypedDict):
    """Return value of ``analyze_action_xt_chains``."""

    scope: str
    n_requested: int
    n_returned: int
    chains: list[ActionXTChainRowDict]


class ActionXTRatingRowDict(TypedDict):
    """One player action-threat row."""

    jugador_id: str
    jugador_name: str
    equipo: str | None
    minutes: float
    possession: float
    threat_sum: float
    rating: float
    rating_published: str


class ActionXTRatingDict(TypedDict):
    """Table returned by ``analyze_action_xt_rating``."""

    scope: str
    torneo: str
    equipo: str | None
    n_players: int
    minutes_threshold: float
    rows: list[ActionXTRatingRowDict]


class ActionXTChainPlotResultDict(TypedDict):
    """Return value of ``plot_action_xt_chain``."""

    figure: Figure
    chain_id: str
    danger_published: str
    n_actions: int


class ActionXTChainPlotsResultDict(TypedDict):
    """Return value of ``plot_action_xt_chain_ranks`` (one or many figures)."""

    n_returned: int
    plots: list[ActionXTChainPlotResultDict]


class ActionXTBarsResultDict(TypedDict):
    """Return value of ``plot_action_xt_bars``."""

    figure: Figure
    torneo: str
    n_players: int
    footer: str
    labels: list[str]


class FinalThirdZoneDict(TypedDict):
    """One cell of the final-third entry grid."""

    zone_id: str
    count: int
    xg_sum: float
    xg_published: str
    goals: int


class FinalThirdEntryDict(TypedDict):
    """One chain's first arrival beyond the final-third line."""

    x0: float
    y0: float
    x1: float
    y1: float
    zone_id: str
    shot_xg: float
    goal: bool


class FinalThirdEntriesResultDict(TypedDict):
    """Return value of ``analyze_final_third_entries``."""

    scope: str
    lado: str
    equipo: str
    rival: str | None
    fecha: str | None
    anio: int
    torneo: str
    n_matches: int
    n_entries: int
    xg_sum: float
    xg_published: str
    n_goals: int
    zones: list[FinalThirdZoneDict]
    entries: list[FinalThirdEntryDict]


class FinalThirdEntriesPlotResultDict(TypedDict):
    """Return value of ``plot_final_third_entries``."""

    figure: Figure
    n_entries: int
    xg_published: str


class MatchMomentumPeriodDict(TypedDict):
    """One half of the unsmoothed home-minus-away series."""

    period: int
    minutes: list[int]
    difference: list[float]


class MatchMomentumGoalDict(TypedDict):
    """A goal mark. ``team`` is the slug that is credited."""

    period: int
    minute: int
    team: str


class MatchMomentumResultDict(TypedDict):
    """Return value of ``analyze_match_momentum``."""

    source: Literal["position", "action"]
    anio: int
    torneo: str
    fecha: str
    home_slug: str
    away_slug: str
    periods: list[MatchMomentumPeriodDict]
    goals: list[MatchMomentumGoalDict]
    score: dict[str, int]


class MatchMomentumPlotResultDict(TypedDict):
    """Return value of ``plot_match_momentum``."""

    figure: Figure
    source: Literal["position", "action"]


class PlayerActionXTCellDict(TypedDict):
    """One cell of the player action-xT grid."""

    cell_id: str
    threat: float
    threat_published: str


class PlayerActionXTPointDict(TypedDict):
    """Origin of one pass or carry. The cell total is credited here."""

    x: float
    y: float


class PlayerActionXTHighlightDict(TypedDict):
    """One of the three actions drawn beside the pitch."""

    x0: float
    y0: float
    x1: float
    y1: float
    threat: float
    threat_published: str
    minute: int
    fecha: str | None
    label: str
    kind: str


class PlayerActionXTResultDict(TypedDict):
    """Return value of ``analyze_player_action_xt``."""

    scope: str
    equipo: str
    rival: str | None
    fecha: str | None
    anio: int
    torneo: str
    jugador_id: str
    jugador_name: str
    n_matches: int
    n_actions: int
    threat: float
    threat_published: str
    possession: float | None
    threat_per_match: float
    threat_per_match_possession: float | None
    cells: list[PlayerActionXTCellDict]
    points: list[PlayerActionXTPointDict]
    highlights: list[PlayerActionXTHighlightDict]


class PlayerActionXTPlotResultDict(TypedDict):
    """Return value of ``plot_player_action_xt``."""

    figure: Figure
    n_actions: int
    threat_published: str
