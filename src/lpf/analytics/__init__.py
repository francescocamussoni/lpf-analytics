"""Public API for ``lpf.analytics``.

Stats functions (``analyze_*``, ``fit_xg_model``) load events and return
TypedDicts. Shot maps (``plot_shot_map_*``), the player pass map
(``plot_pass_map_player``), the club passing network
(``plot_pass_network``), pass heatmaps (``plot_pass_heatmap``,
``plot_danger_pass_heatmap``), final-third entries
(``plot_final_third_entries``), the player action-xT map
(``plot_player_action_xt``) and match momentum (``plot_match_momentum``)
return a figure plus counts.
Analyzers and the viz stack are imported inside each function so that
``import lpf.analytics`` does not pull pandas, sklearn or matplotlib
(research.md R7).  Calling a function requires the ``analytics`` extra.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, cast

from lpf.analytics.config import configure
from lpf.analytics.models.plus_minus import PlusMinusModel
from lpf.analytics.models.xt import ThreatSurface
from lpf.analytics.types import (
    ActionXTBarsResultDict,
    ActionXTChainPlotResultDict,
    ActionXTChainPlotsResultDict,
    ActionXTChainsResultDict,
    ActionXTFitMetricsDict,
    ActionXTRatingDict,
    FinalThirdEntriesPlotResultDict,
    FinalThirdEntriesResultDict,
    PlayerActionXTPlotResultDict,
    PlayerActionXTResultDict,
    MatchMomentumPlotResultDict,
    MatchMomentumResultDict,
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
    XTBarsResultDict,
    XTFitMetricsDict,
    XTRatingDict,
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
    anio: str | None = None,
) -> tuple[list, str, str | None, str | None]:
    """Filter events to one player when ``jugador`` is provided."""
    if not jugador:
        return events, scope, None, None

    from lpf.analytics.data.player_registry import PlayerRegistry

    years = loader.years_for_equipo_scope(  # type: ignore[attr-defined]
        equipo, torneo=torneo, partido=partido, anio=anio
    )
    registry = PlayerRegistry.get_instance()
    jugador_id, jugador_name = registry.resolve_jugador(jugador, events, years=years)
    filtered = [event for event in events if event.player_id == jugador_id]
    return filtered, f"player-{scope}", jugador_id, jugador_name


def analyze_shots(
    equipo: str,
    *,
    anio: int | None = None,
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
    anio : int | None, optional
        Calendar year. Required when ``torneo`` is set.
    torneo : str | None, optional
        ``apertura`` or ``clausura``. If ``None`` and ``partido`` is also ``None``,
        aggregates every phase.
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
    from lpf.analytics.analysis.xg_model import fit_model
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.models.store import ensure_xg
    from lpf.analytics.models.xg import ModelXGStrategy

    loader = DataLoader.get_instance()
    year = None if anio is None else str(anio)
    events, scope = loader.load_events_for_equipo(
        equipo, torneo=torneo, partido=partido, anio=year
    )
    events, scope, jugador_id, jugador_name = _apply_jugador_filter(
        events,
        scope,
        jugador,
        loader,
        equipo,
        torneo,
        partido,
        year,
    )

    estimator = xg_model if xg_model is not None else ensure_xg(lambda: fit_model()[0])
    strategy = ModelXGStrategy(estimator)
    coverage = loader.summarize_coverage(
        anio=year, equipo=equipo, torneo=torneo, partido=partido
    )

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
    anio: int | None = None,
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
    anio : int | None, optional
        Calendar year. Required when ``torneo`` is set.
    torneo : str | None, optional
        ``apertura`` or ``clausura``, for match disambiguation.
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
    year = None if anio is None else str(anio)
    events, _ = loader.load_events_for_equipo(
        equipo, torneo=torneo, partido=partido, anio=year
    )
    events, _scope, jugador_id, jugador_name = _apply_jugador_filter(
        events,
        "match",
        jugador,
        loader,
        equipo,
        torneo,
        partido,
        year,
    )
    coverage = loader.summarize_coverage(
        anio=year, equipo=equipo, torneo=torneo, partido=partido
    )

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
    anio: int | None = None,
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
    anio : int | None, optional
        Calendar year. Required when ``torneo`` is set.
    torneo : str | None, optional
        ``apertura`` or ``clausura``, for match resolution.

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
        meta = loader.resolve_match_for_equipo(
            equipo, partido, torneo=torneo, anio=None if anio is None else str(anio)
        )
        match_events.append(loader.load_full_match_events(meta))
        team_ids.append(loader.team_id_for_match(meta, equipo))
        years.append(int(meta.anio) if meta.anio.isdigit() else int(meta.kickoff_date[:4]))

    coverage = loader.summarize_coverage(
        anio=None if anio is None else str(anio),
        equipo=equipo,
        torneo=torneo,
        partidos=partidos,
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
    anio: int | None = None,
    torneo: str | None = None,
    partido: str | None = None,
) -> HeatmapStatsDict:
    """
    Return pass-origin heat-map statistics (count and KDE peak zone).

    Parameters
    ----------
    equipo : str
        Team slug (e.g. ``"boca-juniors"``).
    anio : int | None, optional
        Calendar year. Required when ``torneo`` is set.
    torneo : str | None, optional
        ``apertura`` or ``clausura``. Aggregates that phase.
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
    year = None if anio is None else str(anio)

    if torneo and partido:
        loader.resolve_match_for_equipo(equipo, partido, torneo=torneo, anio=year)
        events, _ = loader.load_events_for_equipo(
            equipo, torneo=torneo, partido=partido, anio=year
        )
        scope = "match"
    elif partido:
        events, scope = loader.load_events_for_equipo(equipo, partido=partido, anio=year)
    else:
        events, scope = loader.load_events_for_equipo(equipo, torneo=torneo, anio=year)

    coverage = loader.summarize_coverage(
        anio=year, equipo=equipo, torneo=torneo, partido=partido
    )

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
    n_trials: int = 40,
) -> tuple[BaseEstimator, XGModelMetricsDict]:
    """
    Fit an expected-goals model on the full Argentina event dataset.

    Parameters
    ----------
    random_state : int, optional
        Seed for the train/test split and the hyperparameter search. Default ``42``.
    n_trials : int, optional
        Optuna trials on the training matches, scored by Brier. Default ``40``.
        The hold-out matches are not used to choose the booster.

    Returns
    -------
    model : sklearn.pipeline.Pipeline
        Fitted preprocessor and ``XGBClassifier``. The angle column is the
        goal-mouth opening in degrees. Pass to ``analyze_shots(xg_model=model)``.
    metrics : XGModelMetricsDict
        Hold-out AUC-ROC and Brier, the chosen booster, the inner search Brier,
        feature importances, and sample sizes.

    Raises
    ------
    RuntimeError
        If fewer than 100 shot events are found across the dataset.
    FileNotFoundError
        If the resolved data root is missing or has no event data.
        The message includes the path and cascade origin.

    """
    from lpf.analytics.analysis.xg_model import fit_model

    return fit_model(random_state=random_state, n_trials=n_trials)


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
        Does not select a year or a phase. ``None``, ``apertura`` and ``clausura``
        all fit every complete match in the data root.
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
    phase = torneo in {"apertura", "clausura"}
    coverage = loader.summarize_coverage(
        torneo=None if phase else torneo
    )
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
    anio: int,
    equipo: str | None = None,
) -> RadarStatsDict:
    """
    Return per-90 team metrics for a tournament.

    Parameters
    ----------
    torneo : str
        ``apertura`` or ``clausura``.
    anio : int
        Calendar year of that phase.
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
    loader.require_torneo(torneo, anio=str(anio))

    team_events, match_counts = loader.load_tournament_team_data(torneo, anio=str(anio))
    coverage = loader.summarize_coverage(anio=str(anio), torneo=torneo)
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
    anio: int,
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
        ``apertura`` or ``clausura``.
    anio : int
        Calendar year of that phase.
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
    from lpf.analytics.analysis.xg_model import fit_model
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.models.store import ensure_xg
    from lpf.analytics.models.xg import ModelXGStrategy

    loader = DataLoader.get_instance()
    loader.require_torneo(torneo, anio=str(anio))
    coverage = loader.summarize_coverage(anio=str(anio), torneo=torneo, equipo=equipo)
    estimator = xg_model if xg_model is not None else ensure_xg(lambda: fit_model()[0])
    strategy = ModelXGStrategy(estimator)
    analyzer = PlayerRadarAnalyzer(xg_strategy=strategy)
    return analyzer.compute(
        equipo=equipo,
        anio=anio,
        torneo=torneo,
        jugador=jugador,
        coverage=coverage,
    )


def plot_radar_player(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    jugador: str,
    xg_model: BaseEstimator | None = None,
) -> PlayerRadarResultDict:
    """Draw the player radar. Does not write files. Consumes ``analyze_radar_player``."""
    from lpf.analytics.viz.player_radar import render_player_radar

    stats = analyze_radar_player(
        equipo, anio=anio, torneo=torneo, jugador=jugador, xg_model=xg_model
    )
    return render_player_radar(stats)


def plot_shot_map_vs_rival(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str,
    fecha: str | None = None,
) -> ShotMapResultDict:
    """Draw both clubs' shots for one fixture. Does not write files."""
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.viz.shot_map import ShotMap

    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio), torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    return ShotMap().vs_rival(meta=meta)


def plot_shot_map_player(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    jugador: str,
) -> ShotMapResultDict:
    """Draw one player's shots in a tournament. Does not write files."""
    from lpf.analytics.viz.shot_map import ShotMap

    return ShotMap().player(anio=anio, torneo=torneo, equipo=equipo, jugador=jugador)


def plot_pass_map_player(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str,
    fecha: str | None = None,
    jugador: str,
) -> PassMapResultDict:
    """Draw one player's open-play passes in one fixture. Does not write files."""
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.viz.pass_map import PassMap

    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio), torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    return PassMap().player(meta=meta, jugador=jugador, equipo=equipo)


def plot_pass_network(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str,
    fecha: str | None = None,
    umbral: int = 1,
) -> PassNetworkResultDict:
    """Draw one club's starting-XI passing network for one fixture. Does not write files.

    Identifies the match with ``anio`` + ``torneo`` + ``equipo`` + ``rival``.
    There is no ``partido`` or ``jugador`` argument; ``umbral`` only filters
    drawn edges (integer ≥ 1).
    """
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.viz.pass_network import PassNetwork

    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio), torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    return PassNetwork().club(meta=meta, equipo=equipo, umbral=umbral)


def plot_pass_heatmap(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    bins_x: int = 6,
    bins_y: int = 5,
    jugadores: bool = False,
    punto: Literal["salida", "recepcion"] = "salida",
) -> PassHeatmapResultDict:
    """Draw a club's open-play pass heatmap (fixture or tournament).

    ``punto`` is ``salida`` (origin) or ``recepcion`` (destination). Cruce
    when ``rival`` is set; the club's matches in the tournament when it is
    omitted. ``fecha`` only narrows the cruce. ``jugadores`` adds a side
    barplot of the top passers. There is no ``partido`` or ``jugador``
    argument. Does not write files.
    """
    from lpf.analytics.viz.pass_heatmap import PassHeatmap

    return PassHeatmap().club(
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        bins_x=bins_x,
        bins_y=bins_y,
        kind="passes",
        jugadores=jugadores,
        punto=punto,
    )


def plot_danger_pass_heatmap(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    bins_x: int = 6,
    bins_y: int = 5,
    jugadores: bool = False,
    punto: Literal["salida", "recepcion"] = "salida",
) -> PassHeatmapResultDict:
    """Draw a club's danger-pass heatmap (fixture or tournament).

    Same selectors as ``plot_pass_heatmap``, including ``punto``.
    ``jugadores`` adds a side barplot. Does not write files.
    """
    from lpf.analytics.viz.pass_heatmap import PassHeatmap

    return PassHeatmap().club(
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        bins_x=bins_x,
        bins_y=bins_y,
        kind="danger_passes",
        jugadores=jugadores,
        punto=punto,
    )


def fit_xt_surface(
    *,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> tuple[ThreatSurface, XTFitMetricsDict]:
    """Fit the 16×12 surface on every complete match. Does not write a file."""
    from lpf.analytics.analysis.xt_surface import fit_xt_surface as _fit

    return _fit(
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )


def analyze_xt_rating(
    surface: ThreatSurface,
    *,
    anio: int,
    torneo: str,
    jugador: str | None = None,
    credit: str = "added",
    equipo: str | None = None,
    partido: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTRatingDict:
    """Rate one tournament from a frozen surface. Does not refit or write a file."""
    from lpf.analytics.analysis.xt_rating import analyze_xt_rating as _rate

    return _rate(
        surface,
        anio=anio,
        torneo=torneo,
        jugador=jugador,
        credit=credit,
        equipo=equipo,
        partido=partido,
        rival=rival,
        fecha=fecha,
    )


def plot_xt_surface(
    surface: ThreatSurface,
    *,
    anio: int | None = None,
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
        surface,
        anio=anio,
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )


def plot_xt_bars(
    surface: ThreatSurface,
    *,
    anio: int,
    torneo: str,
    jugador: str | None = None,
    credit: str = "added",
    equipo: str | None = None,
    partido: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTBarsResultDict:
    """Draw the tournament rating. Does not refit or write a PNG."""
    from lpf.analytics.viz.xt import plot_xt_bars as _plot

    return _plot(
        surface,
        anio=anio,
        torneo=torneo,
        jugador=jugador,
        credit=credit,
        equipo=equipo,
        partido=partido,
        rival=rival,
        fecha=fecha,
    )


def fit_action_xt(
    *,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
    random_state: int = 42,
) -> tuple["ActionThreatModel", "ActionXTFitMetricsDict"]:
    """Fit action-based expected threat on every complete match. Does not write a file."""
    from lpf.analytics.analysis.action_xt_fit import fit_action_xt as _fit

    return _fit(
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
        random_state=random_state,
    )


def analyze_action_xt_chains(
    model: "ActionThreatModel",
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    n: int = 10,
    goal_end: bool | None = None,
) -> "ActionXTChainsResultDict":
    """Rank dangerous possession chains. Does not refit or write a file."""
    from lpf.analytics.analysis.action_xt_chains import (
        analyze_action_xt_chains as _analyze,
    )

    return _analyze(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        partido=partido,
        jugador=jugador,
        n=n,
        goal_end=goal_end,
    )


def analyze_action_xt_rating(
    model: "ActionThreatModel",
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
) -> "ActionXTRatingDict":
    """Rate players by action threat. Does not refit or write a file."""
    from lpf.analytics.analysis.action_xt_rating import (
        analyze_action_xt_rating as _rate,
    )

    return _rate(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        partido=partido,
        jugador=jugador,
    )


def plot_action_xt_chain(
    chain: object,
    *,
    club_slug: str | None = None,
) -> "ActionXTChainPlotResultDict":
    """Draw one action chain. Does not write a PNG."""
    from lpf.analytics.viz.action_xt import plot_action_xt_chain as _plot

    return _plot(chain, club_slug=club_slug)  # type: ignore[arg-type]


def plot_action_xt_chain_ranks(
    model: "ActionThreatModel",
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    n: int = 10,
    rank: int | None = None,
    goal_end: bool | None = None,
) -> "ActionXTChainPlotsResultDict":
    """Draw one or many ranked chains. Does not write PNGs."""
    from lpf.analytics.viz.action_xt import plot_action_xt_chain_ranks as _plot

    return _plot(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        n=n,
        rank=rank,
        goal_end=goal_end,
    )


def analyze_final_third_entries(
    *,
    anio: int,
    torneo: str,
    equipo: str,
    lado: Literal["favor", "contra"],
    rival: str | None = None,
    fecha: str | None = None,
) -> "FinalThirdEntriesResultDict":
    """Credit open-play final-third entries. Does not refit or write a file."""
    from lpf.analytics.analysis.final_third_entries import (
        analyze_final_third_entries as _analyze,
    )

    return _analyze(
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        lado=lado,
        rival=rival,
        fecha=fecha,
    )


def plot_final_third_entries(
    result: "FinalThirdEntriesResultDict",
) -> "FinalThirdEntriesPlotResultDict":
    """Draw one side's final-third entries. Does not write a PNG."""
    from lpf.analytics.viz.final_third_entries import (
        plot_final_third_entries as _plot,
    )

    return _plot(result)


def analyze_player_action_xt(
    model: "ActionThreatModel",
    *,
    anio: int,
    torneo: str,
    equipo: str,
    jugador: str,
    rival: str | None = None,
    fecha: str | None = None,
) -> "PlayerActionXTResultDict":
    """Sum one player's pass and carry threat. Does not refit or write a file."""
    from lpf.analytics.analysis.player_action_xt import (
        analyze_player_action_xt as _analyze,
    )

    return _analyze(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        jugador=jugador,
        rival=rival,
        fecha=fecha,
    )


def plot_player_action_xt(
    result: "PlayerActionXTResultDict",
) -> "PlayerActionXTPlotResultDict":
    """Draw one player's action xT. Does not write a PNG."""
    from lpf.analytics.viz.player_action_xt import plot_player_action_xt as _plot

    return _plot(result)


def analyze_match_momentum(
    *,
    anio: int,
    torneo: str,
    equipo: str,
    rival: str,
    fecha: str,
    source: Literal["position", "action"],
) -> "MatchMomentumResultDict":
    """Home-minus-away threat for one match. Does not smooth or write a file."""
    from lpf.analytics.analysis.match_momentum import (
        analyze_match_momentum as _analyze,
    )

    return _analyze(
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        source=source,
    )


def plot_match_momentum(
    result: "MatchMomentumResultDict",
) -> "MatchMomentumPlotResultDict":
    """Draw one match's momentum. Does not write a PNG."""
    from lpf.analytics.viz.match_momentum import plot_match_momentum as _plot

    return _plot(result)


def plot_action_xt_bars(
    model: "ActionThreatModel",
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> "ActionXTBarsResultDict":
    """Draw action-threat player bars. Does not refit or write a PNG."""
    from lpf.analytics.viz.action_xt import plot_action_xt_bars as _plot

    return _plot(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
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
    "ActionThreatModel",
    "ActionXTBarsResultDict",
    "ActionXTChainPlotResultDict",
    "ActionXTChainPlotsResultDict",
    "ActionXTChainsResultDict",
    "ActionXTFitMetricsDict",
    "ActionXTRatingDict",
    "FinalThirdEntriesPlotResultDict",
    "FinalThirdEntriesResultDict",
    "MatchMomentumPlotResultDict",
    "MatchMomentumResultDict",
    "PlayerActionXTPlotResultDict",
    "PlayerActionXTResultDict",
    "ThreatSurface",
    "XGModelMetricsDict",
    "XTBarsResultDict",
    "XTFitMetricsDict",
    "XTRatingDict",
    "XTSurfaceResultDict",
    "analyze_action_xt_chains",
    "analyze_action_xt_rating",
    "analyze_final_third_entries",
    "analyze_player_action_xt",
    "analyze_pass_heatmap",
    "analyze_pass_network",
    "analyze_match_momentum",
    "analyze_passes",
    "analyze_plus_minus_player",
    "analyze_plus_minus_ranking",
    "analyze_radar",
    "analyze_radar_player",
    "analyze_shots",
    "analyze_xt_rating",
    "configure",
    "fit_action_xt",
    "fit_plus_minus",
    "fit_xg_model",
    "fit_xt_surface",
    "plot_action_xt_bars",
    "plot_action_xt_chain",
    "plot_action_xt_chain_ranks",
    "plot_danger_pass_heatmap",
    "plot_final_third_entries",
    "plot_match_momentum",
    "plot_pass_heatmap",
    "plot_player_action_xt",
    "plot_pass_map_player",
    "plot_pass_network",
    "plot_radar_player",
    "plot_shot_map_player",
    "plot_shot_map_vs_rival",
    "plot_xt_bars",
    "plot_xt_surface",
]


def __getattr__(name: str) -> object:
    """Load the action-threat model only when a caller asks for it."""
    if name == "ActionThreatModel":
        from lpf.analytics.models.action_xt import ActionThreatModel

        return ActionThreatModel
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
