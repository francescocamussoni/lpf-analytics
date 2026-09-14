"""Public API for ``lpf.analytics``.

The six analysis functions keep the same signatures as before unification
(FR-009, contracts/python-api.md).  Only the import path changed.

Analyzers and the data layer are imported inside each function so that
``import lpf.analytics`` does not pull pandas, matplotlib or sklearn
(research.md R7).  Calling a function requires the ``analytics`` extra.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from lpf.analytics.config import configure
from lpf.analytics.types import (
    HeatmapStatsDict,
    NetworkStatsDict,
    PassStatsDict,
    RadarStatsDict,
    ShotStatsDict,
    XGModelMetricsDict,
)

if TYPE_CHECKING:
    from matplotlib.figure import Figure
    from sklearn.base import BaseEstimator


def _build_subtitle(
    scope: str,
    torneo: str | None,
    partido: str | None,
    *,
    kickoff_date: str | None = None,
) -> str:
    """Compose the secondary heading line describing the analysed scope."""
    from lpf.analytics.viz.labels import build_scope_subtitle

    del scope, partido
    return build_scope_subtitle(torneo=torneo, kickoff_date=kickoff_date)


def _year_for_labels(torneo: str | None, kickoff_date: str | None) -> int | None:
    if kickoff_date:
        try:
            return int(kickoff_date[:4])
        except (TypeError, ValueError):
            pass
    from lpf.analytics.viz.labels import year_from_torneo

    return year_from_torneo(torneo)


def _club_label(slug: str, year: int | None) -> str:
    from lpf.analytics.data.team_registry import TeamRegistry

    return TeamRegistry.get_instance().display_name_for_slug(slug, year)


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


def plot_shots(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    incluir_rival: bool = False,
    xg_model: BaseEstimator | None = None,
) -> tuple[Figure, ShotStatsDict]:
    """
    Plot shot locations and return shot statistics for a given scope.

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
    incluir_rival : bool, optional
        Also plot the opponents' attempts, mirrored onto the left-hand goal and
        drawn in a contrasting colour. Statistics still describe ``equipo`` only.
    xg_model : BaseEstimator | None, optional
        Pre-fitted sklearn estimator from ``fit_xg_model()``. When ``None``, uses
        a distance+angle fallback formula.

    Returns
    -------
    fig : matplotlib.figure.Figure
        Pitch figure with shots plotted. ``equipo`` always attacks to the right.
    stats : ShotStatsDict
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
    events, rival_events, scope = loader.load_events_with_rival(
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

    match_meta = None
    if partido:
        match_meta = loader.resolve_match_for_equipo(equipo, partido, torneo=torneo)
    kickoff = match_meta.kickoff_date if match_meta is not None else None
    year = _year_for_labels(torneo, kickoff)
    equipo_label = _club_label(equipo, year)
    rival_slug = match_meta.opponent_of(equipo) if match_meta is not None else None
    rival_label = _club_label(rival_slug, year) if rival_slug else None

    from lpf.analytics.viz.labels import crest_path_for_slug

    left_crest = crest_path_for_slug(equipo)
    right_crest = crest_path_for_slug(rival_slug) if rival_slug else None
    if jugador_name:
        title = f"Tiros — {jugador_name}"
        right_crest = None
    elif rival_label:
        title = f"{equipo_label} vs {rival_label}"
    else:
        title = f"Tiros — {equipo_label}"
        right_crest = None

    strategy = ModelXGStrategy(xg_model) if xg_model is not None else FallbackXGStrategy()
    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)
    legend_rival = rival_label if match_meta is not None else None

    analyzer = ShotAnalyzer()
    fig, stats = analyzer.run(
        events,
        equipo=equipo,
        scope=scope,
        title=title,
        xg_strategy=strategy,
        coverage=coverage,
        subtitle=_build_subtitle(scope, torneo, partido, kickoff_date=kickoff),
        rival_events=rival_events if incluir_rival else None,
        jugador_id=jugador_id,
        jugador_name=jugador_name,
        equipo_label=equipo_label,
        rival_label=legend_rival,
        left_crest=left_crest,
        right_crest=right_crest,
    )
    return fig, cast(ShotStatsDict, stats)


def plot_passes(
    equipo: str,
    partido: str | None = None,
    *,
    torneo: str | None = None,
    jugador: str | None = None,
) -> tuple[Figure, PassStatsDict]:
    """
    Plot pass map for a single match.

    Parameters
    ----------
    equipo : str
        Team slug (e.g. ``"boca-juniors"``).
    partido : str | None
        Match ID (``source_match_id``). Required — pass maps are single-match only.
    torneo : str | None, optional
        Season slug for match disambiguation.
    jugador : str | None, optional
        Opta ``player_id`` or ``matchName`` / apellido. Filters to that player's
        passes in the selected match.

    Returns
    -------
    fig : matplotlib.figure.Figure
        Pitch figure with pass arrows (green = success, red = fail).
    stats : PassStatsDict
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
            "partido is required for plot_passes — pass maps are restricted "
            "to single-match scope"
        )

    from lpf.analytics.analysis.passes import PassAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    events, _ = loader.load_events_for_equipo(equipo, torneo=torneo, partido=partido)
    events, scope, jugador_id, jugador_name = _apply_jugador_filter(
        events,
        "match",
        jugador,
        loader,
        equipo,
        torneo,
        partido,
    )

    match_meta = loader.resolve_match_for_equipo(equipo, partido, torneo=torneo)
    year = _year_for_labels(torneo, match_meta.kickoff_date)
    equipo_label = _club_label(equipo, year)
    title = f"Pases — {jugador_name}" if jugador_name else f"Pases — {equipo_label}"
    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)

    analyzer = PassAnalyzer()
    fig, stats = analyzer.run(
        events,
        equipo=equipo,
        partido=partido,
        title=title,
        coverage=coverage,
        subtitle=_build_subtitle(
            scope, torneo, partido, kickoff_date=match_meta.kickoff_date
        ),
        jugador_id=jugador_id,
        jugador_name=jugador_name,
    )
    return fig, cast(PassStatsDict, stats)


def plot_pass_network(
    equipo: str,
    partidos: list[str],
    *,
    torneo: str | None = None,
) -> tuple[Figure, NetworkStatsDict]:
    """
    Plot passing network for one or more matches.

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
    fig : matplotlib.figure.Figure
        Pitch figure with player nodes and directed pass edges.
    stats : NetworkStatsDict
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

    title = f"Passing network — {equipo}"
    if torneo:
        title += f" ({torneo})"
    if len(partidos) > 1:
        title += f" · {len(partidos)} matches"

    coverage = loader.summarize_coverage(
        equipo=equipo, torneo=torneo, partidos=partidos
    )

    analyzer = NetworkAnalyzer()
    fig, stats = analyzer.run(
        match_events,
        team_ids=team_ids,
        equipo=equipo,
        title=title,
        registry=registry,
        years=years,
        matches_aggregated=len(partidos),
        coverage=coverage,
    )
    return fig, cast(NetworkStatsDict, stats)


def plot_pass_heatmap(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
) -> tuple[Figure, HeatmapStatsDict]:
    """
    Plot a KDE heat map of pass origins.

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
    fig : matplotlib.figure.Figure
        Pitch figure with KDE heat map overlay.
    stats : HeatmapStatsDict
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
            "plot_pass_heatmap requires either torneo or partido — "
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

    title = f"Pass heat map — {equipo}"
    if torneo:
        title += f" ({torneo})"
    if partido:
        title += f" · match {partido}"

    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)

    analyzer = HeatmapAnalyzer()
    fig, stats = analyzer.run(
        events,
        equipo=equipo,
        scope=scope,
        title=title,
        coverage=coverage,
    )
    return fig, cast(HeatmapStatsDict, stats)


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
    model : sklearn.base.BaseEstimator
        Fitted ``LogisticRegression`` estimator. Pass to ``plot_shots(xg_model=model)``.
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
    from lpf.analytics.analysis.xg_model import XGModelAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    match_batches = loader.load_all_match_batches()
    coverage = loader.summarize_coverage()
    analyzer = XGModelAnalyzer()
    return analyzer.fit(match_batches, coverage=coverage, random_state=random_state)


def plot_radar(
    torneo: str,
    *,
    equipo: str | None = None,
) -> tuple[Figure, RadarStatsDict]:
    """
    Plot a pizza/radar chart of team metrics for a tournament.

    Parameters
    ----------
    torneo : str
        Season slug (e.g. ``"liga-profesional-argentina-2026"``).
    equipo : str | None, optional
        Team slug to highlight. Other teams are shown as grey outlines.

    Returns
    -------
    fig : matplotlib.figure.Figure
        ``mplsoccer.PyPizza`` figure.
    stats : RadarStatsDict
        Per-team per-90 metric values and axis names.

    Raises
    ------
    FileNotFoundError
        If ``torneo`` is not found, or the resolved data root is missing
        or empty.  The message includes the path and cascade origin.

    """
    from lpf.analytics.analysis.radar import RadarAnalyzer
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    loader.require_torneo(torneo)

    team_events, match_counts = loader.load_tournament_team_data(torneo)
    coverage = loader.summarize_coverage(torneo=torneo)
    analyzer = RadarAnalyzer()
    fig, stats = analyzer.run(
        team_events,
        match_counts,
        torneo=torneo,
        coverage=coverage,
        equipo=equipo,
    )
    return fig, cast(RadarStatsDict, stats)


__all__ = [
    "HeatmapStatsDict",
    "NetworkStatsDict",
    "PassStatsDict",
    "RadarStatsDict",
    "ShotStatsDict",
    "XGModelMetricsDict",
    "configure",
    "fit_xg_model",
    "plot_pass_heatmap",
    "plot_pass_network",
    "plot_passes",
    "plot_radar",
    "plot_shots",
]
