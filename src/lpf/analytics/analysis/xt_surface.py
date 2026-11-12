"""Position expected threat: open-play counts and five updates.

Adaptation Notes
----------------
Five updates from a zero vector. Open play only. Goal probability is the
mean packaged xG of the shots in the zone, not goals over shots. Each zone
uses its own transition row; an empty zone stays a row of zeros. A carry is
the run from a successful pass end to the next same-team on-ball action.
``take_on`` is not a move. See ``docs/expected_threat.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

from lpf.analytics.analysis.base import BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import N_ZONES, ThreatSurface, zone_index
from lpf.analytics.types import XTFitMetricsDict
from lpf.core.coverage import Coverage, aggregate_coverage

_OPEN_SHOTS = frozenset({"open_play", "fast_break"})
_SELECTORS = ("equipo", "partido", "torneo", "rival", "fecha", "jugador")


@dataclass(frozen=True)
class Carry:
    """Ball run credited to the player who releases the next action."""

    player_id: str
    origin: int
    destination: int


def _reject_selectors(**selectors: str | None) -> None:
    present = [name for name in _SELECTORS if selectors.get(name)]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            "fit_xt_surface does not accept "
            f"{joined} (scope / alcance). "
            "The surface is fit on every complete match."
        )


def _open_pass_zones(event: CanonicalEvent) -> tuple[int, int] | None:
    if event.type_name != "pass" or event.from_set_piece or not event.located:
        return None
    if event.end_x is None or event.end_y is None:
        return None
    origin = zone_index(event.x, event.y)
    destination = zone_index(event.end_x, event.end_y)
    if origin is None or destination is None:
        return None
    return origin, destination


def _open_shot_zone(event: CanonicalEvent) -> int | None:
    if event.type_name != "shot" or event.own_goal or event.outcome == "own_goal":
        return None
    if event.shot_situation not in _OPEN_SHOTS or not event.located:
        return None
    return zone_index(event.x, event.y)


def _event_order(event: CanonicalEvent) -> tuple[int, int, int, int]:
    return (event.period, event.minute, event.second, event.seq)


def iter_carries(events: list[CanonicalEvent]) -> list[Carry]:
    """Infer carries after successful open-play passes.

    The carrier is the next same-team on-ball player in the same period,
    before an opponent touch or a set piece. The passer himself is not a
    carrier. ``take_on`` is never the start of a carry.
    """
    from lpf.analytics.analysis.player_radar import ON_BALL

    ordered = sorted(events, key=_event_order)
    carries: list[Carry] = []
    for index, event in enumerate(ordered):
        zones = _open_pass_zones(event)
        if zones is None or event.outcome != "success":
            continue
        if not event.player_id or not event.team_id:
            continue
        origin = zones[1]
        for nxt in ordered[index + 1 :]:
            if nxt.period != event.period or nxt.type_name == "period_end":
                break
            if nxt.from_set_piece:
                break
            if nxt.type_name not in ON_BALL:
                continue
            if nxt.team_id != event.team_id or not nxt.player_id:
                break
            if nxt.player_id == event.player_id or not nxt.located:
                break
            destination = zone_index(nxt.x, nxt.y)
            if destination is None:
                break
            carries.append(Carry(nxt.player_id, origin, destination))
            break
    return carries


def _five_updates(
    move_count: list[int],
    shot_count: list[int],
    xg_sum: list[float],
    transitions: dict[tuple[int, int], int],
) -> tuple[
    tuple[float, ...],
    tuple[float, ...],
    tuple[float, ...],
    tuple[float, ...],
    tuple[tuple[float, ...], ...],
]:
    import numpy as np

    moves = np.asarray(move_count, dtype=float)
    shots = np.asarray(shot_count, dtype=float)
    expected = np.asarray(xg_sum, dtype=float)
    actions = moves + shots
    shot_probability = np.zeros(N_ZONES)
    goal_probability = np.zeros(N_ZONES)
    move_probability = np.zeros(N_ZONES)
    active = actions > 0
    shot_probability[active] = shots[active] / actions[active]
    scored = shots > 0
    goal_probability[scored] = expected[scored] / shots[scored]
    move_probability[active] = 1.0 - shot_probability[active]
    transition = np.zeros((N_ZONES, N_ZONES), dtype=float)
    for (origin, destination), count in transitions.items():
        transition[origin, destination] = float(count)
    for origin, total in enumerate(move_count):
        if total > 0:
            transition[origin] /= float(total)
    value = np.zeros(N_ZONES, dtype=float)
    reward = shot_probability * goal_probability
    for _ in range(5):
        value = reward + move_probability * (transition @ value)
    return (
        tuple(float(item) for item in value),
        tuple(float(item) for item in move_probability),
        tuple(float(item) for item in shot_probability),
        tuple(float(item) for item in goal_probability),
        tuple(tuple(float(item) for item in row) for row in transition),
    )


def _packaged_xg():
    """Load the packaged estimator. Missing or unreadable files fail closed."""
    import joblib

    from lpf.analytics.models.xg import ModelXGStrategy, saved_xg_model_path

    path = saved_xg_model_path()
    if not path.is_file():
        raise ValueError(f"Packaged xG model not found: {path}")
    try:
        model = joblib.load(path)
    except Exception as exc:
        raise ValueError(f"Could not read packaged xG model at {path}") from exc
    return ModelXGStrategy(model)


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
    _reject_selectors(
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )
    from lpf.analytics.data.loader import DataLoader

    strategy = _packaged_xg()
    loader = DataLoader.get_instance()
    matches = loader.find_matches()
    complete = [meta for meta in matches if meta.coverage == Coverage.complete]
    if not complete:
        raise ValueError(
            "No complete matches to fit expected threat. "
            "Store at least one match with coverage complete."
        )
    move_count = [0] * N_ZONES
    shot_count = [0] * N_ZONES
    goal_count = [0] * N_ZONES
    xg_sum = [0.0] * N_ZONES
    transitions: dict[tuple[int, int], int] = {}
    n_passes = 0
    n_carries = 0
    n_shots = 0
    n_goals = 0
    for meta in complete:
        events = loader.load_full_match_events(meta)
        xg_values = strategy.predict(events)
        for event, xg in zip(events, xg_values, strict=True):
            zones = _open_pass_zones(event)
            if zones is not None:
                origin, destination = zones
                move_count[origin] += 1
                transitions[(origin, destination)] = transitions.get((origin, destination), 0) + 1
                n_passes += 1
                continue
            zone = _open_shot_zone(event)
            if zone is None:
                continue
            shot_count[zone] += 1
            xg_sum[zone] += float(xg)
            n_shots += 1
            if event.outcome == "goal":
                goal_count[zone] += 1
                n_goals += 1
        for carry in iter_carries(events):
            move_count[carry.origin] += 1
            key = (carry.origin, carry.destination)
            transitions[key] = transitions.get(key, 0) + 1
            n_carries += 1
    xt, move_p, shot_p, goal_p, transition = _five_updates(
        move_count, shot_count, xg_sum, transitions
    )
    match_ids = tuple(sorted(meta.match_id for meta in complete))
    coverage = aggregate_coverage([meta.coverage for meta in matches])
    surface = ThreatSurface(
        xt=xt,
        move_probability=move_p,
        shot_probability=shot_p,
        goal_probability=goal_p,
        transition=transition,
        move_count=tuple(move_count),
        shot_count=tuple(shot_count),
        goal_count=tuple(goal_count),
        n_matches=len(complete),
        match_ids=match_ids,
        n_excluded=len(matches) - len(complete),
        coverage=coverage,
    )
    metrics: XTFitMetricsDict = {
        "n_matches": surface.n_matches,
        "n_excluded": surface.n_excluded,
        "n_passes": n_passes,
        "n_carries": n_carries,
        "n_shots": n_shots,
        "n_goals": n_goals,
        "bins_x": surface.bins_x,
        "bins_y": surface.bins_y,
        "iterations": surface.iterations,
        "open_play": True,
        "coverage": coverage,
    }
    return surface, metrics


class XTSurfaceAnalyzer(BaseAnalyzer):
    """Lazy factory target. ``run`` returns the fit metrics."""

    def run(self, *args: object, **kwargs: object) -> XTFitMetricsDict:
        _surface, metrics = fit_xt_surface(**kwargs)  # type: ignore[arg-type]
        return metrics
