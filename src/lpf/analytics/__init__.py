"""Public API for ``lpf.analytics``.

Stats functions (``analyze_*``, ``fit_xg_model``) load events and return
TypedDicts. Shot maps (``plot_shot_map_*``), the player pass map
(``plot_pass_map_player``), the club passing network
(``plot_pass_network``) and pass heatmaps (``plot_pass_heatmap``,
``plot_danger_pass_heatmap``) return a figure plus counts.
Analyzers and the viz stack are imported inside each function so that
``import lpf.analytics`` does not pull pandas, sklearn or matplotlib
(research.md R7).  Calling a function requires the ``analytics`` extra.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from lpf.analytics.config import configure
from lpf.analytics.models.plus_minus import PlusMinusModel
from lpf.analytics.models.xt import ThreatChain
from lpf.analytics.types import (
    HeatmapStatsDict,
    NetworkStatsDict,
    PassHeatmapResultDict,
    PassMapResultDict,
    PassNetworkResultDict,
    PassStatsDict,
    PlayerRadarResultDict,
    PlayerRadarStatsDict,
    PlusMinusFitMetricsDict,
    PlusMinusPlayerDict,
    PlusMinusRankingDict,
    RadarStatsDict,
    ShotMapResultDict,
    ShotStatsDict,
    XGModelMetricsDict,
    XTActionsResultDict,
    XTFitMetricsDict,
    XTPlayerDict,
    XTRankingDict,
    XTRankingPlotResultDict,
    XTSurfaceResultDict,
)

if TYPE_CHECKING:
    from sklearn.base import BaseEstimator


def _apply_jugador_filter(
    events: list,
    scope: str,
    jugador: str | None,
    loader: object,
    equipo: str,
    torneo: str | None,
    partido: str | None,
) -> tuple[list, str, str | None, str | None]:
    """Filter events to one player when ``jugador`` is provided."""
    if not jugador:
        return events, scope, None, None

    from lpf.analytics.data.player_registry import PlayerRegistry

    years = loader.years_for_equipo_scope(equipo, torneo=torneo, partido=partido)  # type: ignore[attr-defined]
    registry = PlayerRegistry.get_instance()
    jugador_id, jugador_name = registry.resolve_jugador(jugador, events, years=years)
    filtered = [event for event in events if event.player_id == jugador_id]
    return filtered, f"player-{scope}", jugador_id, jugador_name


def analyze_shots(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    xg_model: BaseEstimator | None = None,
) -> ShotStatsDict:
    """
    Return shot statistics for a given scope.

    Parameters
    ----------
    equipo : str
        Team slug (e.g. ``"boca-juniors"``).
    torneo : str | None, optional
        Season slug. If ``None`` and ``partido`` is also ``None``, aggregates all
        tournaments.
    partido : str | None, optional
        Match ID (``source_match_id``). Scopes analysis to a single match.
    jugador : str | None, optional
        Opta ``player_id`` or ``matchName`` / apellido. Filters to that player's
        events within the selected team scope.
    xg_model : BaseEstimator | None, optional
        Pre-fitted sklearn estimator from ``fit_xg_model()``. When ``None``, uses
        a distance+angle fallback formula.

    Returns
    -------
    ShotStatsDict
        Aggregated shot statistics.

    Raises
    ------
    ValueError
        If match resolution is ambiguous.
    FileNotFoundError
        If the resolved data root is missing or has no data for the
        selectors (including an unknown ``equipo``).  The message includes
        the path and cascade origin.

    """
    from lpf.analytics.analysis.shots import ShotAnalyzer
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.models.xg import FallbackXGStrategy, ModelXGStrategy

    loader = DataLoader.get_instance()
    events, scope = loader.load_events_for_equipo(
        equipo, torneo=torneo, partido=partido
    )
    events, scope, jugador_id, jugador_name = _apply_jugador_filter(
        events,
        scope,
        jugador,
        loader,
        equipo,
        torneo,
        partido,
    )

    strategy = ModelXGStrategy(xg_model) if xg_model is not None else FallbackXGStrategy()
    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)

    analyzer = ShotAnalyzer()
    stats = analyzer.run(
        events,
        scope=scope,
        xg_strategy=strategy,
        coverage=coverage,
        jugador_id=jugador_id,
        jugador_name=jugador_name,
    )
    return cast(ShotStatsDict, stats)


def analyze_passes(
    equipo: str,
    partido: str | None = None,
    *,
    torneo: str | None = None,
    jugador: str | None = None,
) -> PassStatsDict:
    """
    Return pass statistics for a single match.

    Parameters
    ----------
    equipo : str
        Team slug (e.g. ``"boca-juniors"``).
    partido : str | None
        Match ID (``source_match_id``). Required — pass stats are single-match only.
    torneo : str | None, optional
        Season slug for match disambiguation.
    jugador : str | None, optional
        Opta ``player_id`` or ``matchName`` / apellido. Filters to that player's
        passes in the selected match.

    Returns
    -------
    PassStatsDict
        Aggregated pass statistics.

    Raises
    ------
    ValueError
        If ``partido`` is not provided or match resolution is ambiguous.
    FileNotFoundError
        If the resolved data root is missing or has no data for the
        selectors.  The message includes the path and cascade origin.

    """
    if not partido:
        raise ValueError(
            "partido is required for analyze_passes — pass statistics are "
            "restricted to a single match"
        )

    from lpf.analytics.analysis.passes import PassAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    events, _ = loader.load_events_for_equipo(equipo, torneo=torneo, partido=partido)
    events, _scope, jugador_id, jugador_name = _apply_jugador_filter(
        events,
        "match",
        jugador,
        loader,
        equipo,
        torneo,
        partido,
    )
    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)

    analyzer = PassAnalyzer()
    stats = analyzer.run(
        events,
        coverage=coverage,
        jugador_id=jugador_id,
        jugador_name=jugador_name,
    )
    return cast(PassStatsDict, stats)


def analyze_pass_network(
    equipo: str,
    partidos: list[str],
    *,
    torneo: str | None = None,
) -> NetworkStatsDict:
    """
    Return passing-network statistics for one or more matches.

    Parameters
    ----------
    equipo : str
        Team slug (e.g. ``"boca-juniors"``).
    partidos : list[str]
        One or more match IDs (``source_match_id`` values).
    torneo : str | None, optional
        Season slug for match resolution and disambiguation.

    Returns
    -------
    NetworkStatsDict
        Network statistics including centrality and top connections.

    Raises
    ------
    ValueError
        If ``partidos`` is empty.
    FileNotFoundError
        If the resolved data root is missing or a match does not involve
        ``equipo``.  The message includes the path and cascade origin.

    """
    if not partidos:
        raise ValueError("partidos must be a non-empty list of match IDs")

    from lpf.analytics.analysis.pass_network import NetworkAnalyzer
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.data.player_registry import PlayerRegistry

    loader = DataLoader.get_instance()
    registry = PlayerRegistry.get_instance()

    match_events: list[list] = []
    team_ids: list[str] = []
    years: list[int] = []

    for partido in partidos:
        meta = loader.resolve_match_for_equipo(equipo, partido, torneo=torneo)
        match_events.append(loader.load_full_match_events(meta))
        team_ids.append(loader.team_id_for_match(meta, equipo))
        years.append(int(meta.kickoff_date[:4]))

    coverage = loader.summarize_coverage(
        equipo=equipo, torneo=torneo, partidos=partidos
    )

    analyzer = NetworkAnalyzer()
    stats = analyzer.run(
        match_events,
        team_ids=team_ids,
        registry=registry,
        years=years,
        matches_aggregated=len(partidos),
        coverage=coverage,
    )
    return cast(NetworkStatsDict, stats)


def analyze_pass_heatmap(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
) -> HeatmapStatsDict:
    """
    Return pass-origin heat-map statistics (count and KDE peak zone).

    Parameters
    ----------
    equipo : str
        Team slug (e.g. ``"boca-juniors"``).
    torneo : str | None, optional
        Season slug. Aggregates all matches in the tournament.
    partido : str | None, optional
        Match ID (``source_match_id``). Scopes the heat map to a single match.

    Returns
    -------
    HeatmapStatsDict
        Pass count, peak zone coordinates, and scope.

    Raises
    ------
    ValueError
        If neither ``torneo`` nor ``partido`` is provided.
    FileNotFoundError
        If the resolved data root is missing, has no data for the
        selectors, or the match does not belong to the tournament.
        The message includes the path and cascade origin.

    """
    if not torneo and not partido:
        raise ValueError(
            "analyze_pass_heatmap requires either torneo or partido — "
            "provide one scope selector"
        )

    from lpf.analytics.analysis.pass_heatmap import HeatmapAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()

    if torneo and partido:
        loader.resolve_match_for_equipo(equipo, partido, torneo=torneo)
        events, _ = loader.load_events_for_equipo(equipo, torneo=torneo, partido=partido)
        scope = "match"
    elif partido:
        events, scope = loader.load_events_for_equipo(equipo, partido=partido)
    else:
        events, scope = loader.load_events_for_equipo(equipo, torneo=torneo)

    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)

    analyzer = HeatmapAnalyzer()
    stats = analyzer.run(
        events,
        scope=scope,
        coverage=coverage,
    )
    return cast(HeatmapStatsDict, stats)


def fit_xg_model(
    *,
    random_state: int = 42,
) -> tuple[BaseEstimator, XGModelMetricsDict]:
    """
    Fit an expected-goals model on the full Argentina event dataset.

    Parameters
    ----------
    random_state : int, optional
        Seed for the train/test split and model fitting. Default ``42``.

    Returns
    -------
    model : sklearn.pipeline.Pipeline
        Fitted preprocessor and ``LogisticRegression``. Pass to
        ``analyze_shots(xg_model=model)``.
    metrics : XGModelMetricsDict
        Hold-out AUC-ROC, Brier score, feature importances, and sample sizes.

    Raises
    ------
    RuntimeError
        If fewer than 100 shot events are found across the dataset.
    FileNotFoundError
        If the resolved data root is missing or has no event data.
        The message includes the path and cascade origin.

    """
    from lpf.analytics.analysis.xg_model import fit_model

    return fit_model(random_state=random_state)


def fit_plus_minus(
    *,
    torneo: str | None = None,
    random_state: int = 42,
) -> tuple[PlusMinusModel, PlusMinusFitMetricsDict]:
    """
    Fit the regularized adjusted plus-minus model.

    Adaptation Notes
    ----------------
    Pantuso and Hvattum (2019) / Gelade and Hvattum (2020) plus-minus on
    lineup segments: ``d/90`` scaling, age curve, similar-player shrinkage,
    red-card dummies, and home advantage. Competition adjustment is omitted
    (one league). A segment already decided at both ends weighs ``1/2.5``.
    The published rating is ``f_AUX``. ``lambda`` is Pantuso's
    published value, 16. ``random_state`` does not change it.
    See ``docs/plus_minus.md``.

    Parameters
    ----------
    torneo : str or None, optional
        Season slug. ``None`` uses every complete match in the data root.
    random_state : int, optional
        Accepted for a stable signature. It does not change ``lambda``.
        Default ``42``.

    Returns
    -------
    model : PlusMinusModel
        Frozen coefficients. Pass to ``analyze_plus_minus_player`` /
        ``analyze_plus_minus_ranking``.
    metrics : PlusMinusFitMetricsDict
        Match/segment counts, ``lambda = 16``, home advantage, coverage.

    Raises
    ------
    FileNotFoundError
        Data root empty or ``torneo`` unknown (path + cascade origin).
    RuntimeError
        No complete matches with a starting XI / no segments.

    """
    from lpf.analytics.analysis.plus_minus import PlusMinusAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    if torneo:
        loader.require_torneo(torneo)
    coverage = loader.summarize_coverage(torneo=torneo)
    analyzer = PlusMinusAnalyzer()
    return analyzer.fit(torneo=torneo, coverage=coverage, random_state=random_state)


def analyze_plus_minus_player(
    jugador: str,
    *,
    model: PlusMinusModel,
) -> PlusMinusPlayerDict:
    """
    Return the plus-minus rating of one player from a fitted model.

    Adaptation Notes
    ----------------
    Same model as ``fit_plus_minus`` / ``docs/plus_minus.md``. Does not
    re-train. ``rating`` is ``f_AUX`` (goals per 90, including age). Minutes
    below 540 still return ``rating`` with ``publicable=False``. One identity
    per player; club is not a selector.

    """
    from lpf.analytics.analysis.plus_minus import PlusMinusAnalyzer

    return PlusMinusAnalyzer().query_player(jugador, model)


def analyze_plus_minus_ranking(
    *,
    model: PlusMinusModel,
) -> PlusMinusRankingDict:
    """
    Rank publicable players (≥ 540 minutes) in the fitted model.

    Adaptation Notes
    ----------------
    Same model as ``fit_plus_minus`` / ``docs/plus_minus.md``. Full-model
    list (no club filter), ordered by ``f_AUX``. Does not re-train.
    Not the enhanced PM of Gelade–Hvattum section 5.

    """
    from lpf.analytics.analysis.plus_minus import PlusMinusAnalyzer

    return PlusMinusAnalyzer().ranking(model)


def analyze_radar(
    torneo: str,
    *,
    equipo: str | None = None,
) -> RadarStatsDict:
    """
    Return per-90 team metrics for a tournament.

    Parameters
    ----------
    torneo : str
        Season slug (e.g. ``"liga-profesional-argentina-2026"``).
    equipo : str | None, optional
        Unused for stats. Accepted so CLI selectors stay aligned; metrics
        include every team in the tournament.

    Returns
    -------
    RadarStatsDict
        Per-team per-90 metric values and axis names.

    Raises
    ------
    FileNotFoundError
        If ``torneo`` is not found, or the resolved data root is missing
        or empty.  The message includes the path and cascade origin.

    """
    del equipo
    from lpf.analytics.analysis.radar import RadarAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    loader.require_torneo(torneo)

    team_events, match_counts = loader.load_tournament_team_data(torneo)
    coverage = loader.summarize_coverage(torneo=torneo)
    analyzer = RadarAnalyzer()
    stats = analyzer.run(
        team_events,
        match_counts,
        torneo=torneo,
        coverage=coverage,
    )
    return cast(RadarStatsDict, stats)


def analyze_radar_player(
    equipo: str,
    *,
    torneo: str,
    jugador: str,
    xg_model: BaseEstimator | None = None,
) -> PlayerRadarStatsDict:
    """
    Return position-profile radar stats for one player at one club in a tournament.

    Parameters
    ----------
    equipo : str
        Club slug. Minutes and actions are restricted to this club.
    torneo : str
        Season slug.
    jugador : str
        Opta ``player_id`` or ``matchName`` / apellido.
    xg_model : BaseEstimator | None, optional
        Fitted estimator from ``fit_xg_model``. ``None`` uses the LPF fallback.

    Returns
    -------
    PlayerRadarStatsDict
        Per-90 / rate axes, percentiles vs the position cohort, minutes.

    Raises
    ------
    FileNotFoundError
        Unknown ``torneo`` or empty data root.
    ValueError
        Goalkeeper, fewer than 400 minutes at ``equipo``, or unresolved player.
    """
    from lpf.analytics.analysis.player_radar import PlayerRadarAnalyzer
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.models.xg import FallbackXGStrategy, ModelXGStrategy

    loader = DataLoader.get_instance()
    loader.require_torneo(torneo)
    coverage = loader.summarize_coverage(torneo=torneo, equipo=equipo)
    strategy = ModelXGStrategy(xg_model) if xg_model is not None else FallbackXGStrategy()
    analyzer = PlayerRadarAnalyzer(xg_strategy=strategy)
    return analyzer.compute(
        equipo=equipo,
        torneo=torneo,
        jugador=jugador,
        coverage=coverage,
    )


def plot_radar_player(
    equipo: str,
    *,
    torneo: str,
    jugador: str,
    xg_model: BaseEstimator | None = None,
) -> PlayerRadarResultDict:
    """Draw the player radar. Does not write files. Consumes ``analyze_radar_player``."""
    from lpf.analytics.viz.player_radar import render_player_radar

    stats = analyze_radar_player(
        equipo, torneo=torneo, jugador=jugador, xg_model=xg_model
    )
    return render_player_radar(stats)


def plot_shot_map_vs_rival(
    equipo: str,
    *,
    torneo: str,
    rival: str,
    fecha: str,
) -> ShotMapResultDict:
    """Draw both clubs' shots for one fixture. Does not write files."""
    from lpf.analytics.viz.shot_map import ShotMap

    return ShotMap().vs_rival(
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
    )


def plot_shot_map_player(
    equipo: str,
    *,
    torneo: str,
    jugador: str,
) -> ShotMapResultDict:
    """Draw one player's shots in a tournament. Does not write files."""
    from lpf.analytics.viz.shot_map import ShotMap

    return ShotMap().player(torneo=torneo, equipo=equipo, jugador=jugador)


def plot_pass_map_player(
    equipo: str,
    *,
    torneo: str,
    rival: str,
    fecha: str,
    jugador: str,
) -> PassMapResultDict:
    """Draw one player's open-play passes in one fixture. Does not write files."""
    from lpf.analytics.viz.pass_map import PassMap

    return PassMap().player(
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )


def plot_pass_network(
    equipo: str,
    *,
    torneo: str,
    rival: str,
    fecha: str,
    umbral: int = 1,
) -> PassNetworkResultDict:
    """Draw one club's starting-XI passing network for one fixture. Does not write files.

    Identifies the match with ``torneo`` + ``equipo`` + ``rival`` + ``fecha``.
    There is no ``partido`` or ``jugador`` argument; ``umbral`` only filters
    drawn edges (integer ≥ 1).
    """
    from lpf.analytics.viz.pass_network import PassNetwork

    return PassNetwork().club(
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        umbral=umbral,
    )


def plot_pass_heatmap(
    equipo: str,
    *,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    bins_x: int = 6,
    bins_y: int = 5,
    jugadores: bool = False,
) -> PassHeatmapResultDict:
    """Draw a club's open-play pass-origin heatmap (fixture or tournament).

    Cruce when ``rival`` and ``fecha`` are both set; tournament when both are
    omitted. ``jugadores`` adds a side barplot of the top passers.
    There is no ``partido`` or ``jugador`` argument. Does not write files.
    """
    from lpf.analytics.viz.pass_heatmap import PassHeatmap

    return PassHeatmap().club(
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        bins_x=bins_x,
        bins_y=bins_y,
        kind="passes",
        jugadores=jugadores,
    )


def plot_danger_pass_heatmap(
    equipo: str,
    *,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    bins_x: int = 6,
    bins_y: int = 5,
    jugadores: bool = False,
) -> PassHeatmapResultDict:
    """Draw a club's danger-pass origin heatmap (fixture or tournament).

    Same selectors as ``plot_pass_heatmap``. ``jugadores`` adds a side barplot.
    Does not write files.
    """
    from lpf.analytics.viz.pass_heatmap import PassHeatmap

    return PassHeatmap().club(
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        bins_x=bins_x,
        bins_y=bins_y,
        kind="danger_passes",
        jugadores=jugadores,
    )


def _reject_xt_fit_selectors(**selectors: str | None) -> None:
    present = [name for name, value in selectors.items() if value]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            "fit_xt_chain does not accept "
            f"{joined} (scope / alcance). "
            "The chain is fit on every complete match."
        )


def fit_xt_chain(
    *,
    xg_model: BaseEstimator | None = None,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> tuple[ThreatChain, XTFitMetricsDict]:
    """
    Fit the 192-zone expected-threat chain on every complete match.

    Adaptation Notes
    ----------------
    Singh's 16×12 grid, not Rudd's seven zones. No pressure, no carries,
    no clearance-as-pass, no realized 0/1 goals, no per-match refit.
    ``g_i`` sums each shot's xG; it is not the xG of the cell centre.
    Does not call ``fit_xg_model``. See ``docs/expected_threat.md``.

    Parameters
    ----------
    xg_model : BaseEstimator | None, optional
        Estimator used for shot xG. When omitted, the packaged joblib is
        loaded, or the logistic fallback if that file is missing.

    Returns
    -------
    chain : ThreatChain
        Frozen zone values.
    metrics : XTFitMetricsDict
        Match counts, action counts, ``xg_source`` and coverage.

    Raises
    ------
    ValueError
        If a club, match or tournament selector is provided.
    RuntimeError
        If there is no complete match, or the packaged xG file cannot be read.
    """
    _reject_xt_fit_selectors(
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )
    from lpf.analytics.analysis.xt_chain import XTChainAnalyzer

    return XTChainAnalyzer().fit(xg_model=xg_model)


def analyze_xt_player(
    chain: ThreatChain,
    equipo: str,
    jugador: str,
    *,
    torneo: str,
    partido: str | None = None,
    xg_model: BaseEstimator | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTPlayerDict:
    """
    Return one player's expected-threat contribution from a frozen chain.

    Adaptation Notes
    ----------------
    Same chain as ``fit_xt_chain`` / ``docs/expected_threat.md``. Does not
    refit. A match returns the sum. A tournament divides by matches on the
    pitch, not by every match in the tournament.

    Raises
    ------
    ValueError
        Unknown or ambiguous player, player never on the pitch, or a
        ``passed`` chain queried without ``xg_model``.
    RuntimeError
        Saved xG fingerprint does not match the packaged file.
    """
    from lpf.analytics.analysis.xt_contribution import player_contribution

    return player_contribution(
        chain,
        equipo,
        jugador,
        torneo=torneo,
        partido=partido,
        xg_model=xg_model,
        rival=rival,
        fecha=fecha,
    )


def analyze_xt_ranking(
    chain: ThreatChain,
    equipo: str,
    *,
    torneo: str,
    partido: str | None = None,
    xg_model: BaseEstimator | None = None,
    jugador: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTRankingDict:
    """
    Rank on-pitch players. Order uses the unrounded total.

    Adaptation Notes
    ----------------
    Same chain as ``fit_xt_chain`` / ``docs/expected_threat.md``. A player
    on the pitch with no valued action is included at 0. Does not refit.
    """
    from lpf.analytics.analysis.xt_contribution import team_ranking

    return team_ranking(
        chain,
        equipo,
        torneo=torneo,
        partido=partido,
        xg_model=xg_model,
        jugador=jugador,
        rival=rival,
        fecha=fecha,
    )


def plot_xt_surface(
    chain: ThreatChain,
    *,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> XTSurfaceResultDict:
    """Draw the 16×12 surface. Does not recount events or write a PNG."""
    from lpf.analytics.viz.xt import plot_xt_surface as _plot

    return _plot(
        chain,
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )


def plot_xt_actions(
    chain: ThreatChain,
    equipo: str,
    *,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
    xg_model: BaseEstimator | None = None,
) -> XTActionsResultDict:
    """Draw valued passes and shots. Does not refit. Does not write a PNG."""
    from lpf.analytics.viz.xt import plot_xt_actions as _plot

    return _plot(
        chain,
        equipo,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
        xg_model=xg_model,
    )


def plot_xt_ranking(
    chain: ThreatChain,
    equipo: str,
    *,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    xg_model: BaseEstimator | None = None,
) -> XTRankingPlotResultDict:
    """Draw the team ranking bars. Does not refit. Does not write a PNG."""
    from lpf.analytics.viz.xt import plot_xt_ranking as _plot

    return _plot(
        chain,
        equipo,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        partido=partido,
        jugador=jugador,
        xg_model=xg_model,
    )


__all__ = [
    "HeatmapStatsDict",
    "NetworkStatsDict",
    "PassHeatmapResultDict",
    "PassMapResultDict",
    "PassNetworkResultDict",
    "PassStatsDict",
    "PlayerRadarResultDict",
    "PlayerRadarStatsDict",
    "PlusMinusFitMetricsDict",
    "PlusMinusModel",
    "PlusMinusPlayerDict",
    "PlusMinusRankingDict",
    "RadarStatsDict",
    "ShotMapResultDict",
    "ShotStatsDict",
    "ThreatChain",
    "XGModelMetricsDict",
    "XTActionsResultDict",
    "XTFitMetricsDict",
    "XTPlayerDict",
    "XTRankingDict",
    "XTRankingPlotResultDict",
    "XTSurfaceResultDict",
    "analyze_pass_heatmap",
    "analyze_pass_network",
    "analyze_passes",
    "analyze_plus_minus_player",
    "analyze_plus_minus_ranking",
    "analyze_radar",
    "analyze_radar_player",
    "analyze_shots",
    "analyze_xt_player",
    "analyze_xt_ranking",
    "configure",
    "fit_plus_minus",
    "fit_xg_model",
    "fit_xt_chain",
    "plot_danger_pass_heatmap",
    "plot_pass_heatmap",
    "plot_pass_map_player",
    "plot_pass_network",
    "plot_radar_player",
    "plot_shot_map_player",
    "plot_shot_map_vs_rival",
    "plot_xt_actions",
    "plot_xt_ranking",
    "plot_xt_surface",
]
