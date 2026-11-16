"""Match momentum from one expected-threat source.

The series is the difference of each team's maximum open-play situation in
the minute, cut at 0.1. Halves do not share that maximum. Carries shorter
than five metres are ignored here only. See ``docs/match_momentum.md``.
"""

from __future__ import annotations

import math
from typing import Literal

from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import ThreatSurface, zone_index
from lpf.analytics.types import (
    MatchMomentumGoalDict,
    MatchMomentumPeriodDict,
    MatchMomentumResultDict,
)

Source = Literal["position", "action"]
_SOURCES = frozenset({"position", "action"})
_CAP = 0.1
_MIN_CARRY_M = 5.0
_OPEN_SHOTS = frozenset({"open_play", "fast_break"})

Situation = tuple[int, int, str, float]


def analyze_match_momentum(
    *,
    anio: int,
    torneo: str,
    equipo: str,
    rival: str,
    fecha: str,
    source: str,
) -> MatchMomentumResultDict:
    """One complete match. ``source`` is ``position`` or ``action``."""
    if source not in _SOURCES:
        raise ValueError("source es position o action")

    from lpf.analytics.analysis.action_xt_chains import _teams
    from lpf.analytics.analysis.xt_surface import _canonical_xg
    from lpf.analytics.data.loader import DataLoader
    from lpf.core.coverage import Coverage

    loader = DataLoader.get_instance()
    meta = loader.resolve_fixture(
        anio=str(anio),
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
    )
    if meta.coverage != Coverage.complete:
        raise ValueError("el partido no tiene cobertura complete")
    events = loader.load_full_match_events(meta)
    home_id, away_id = _teams(events)
    if not home_id or not away_id:
        raise ValueError("el partido no tiene los dos equipos")
    venues = loader.venue_slugs(meta)
    if venues is None:
        raise ValueError("el partido no tiene local y visita")
    slug_by_id = {
        loader.team_id_for_match(meta, slug): slug for slug in venues
    }
    home_slug = slug_by_id.get(home_id)
    away_slug = slug_by_id.get(away_id)
    if home_slug is None or away_slug is None:
        raise ValueError("no se pudo asignar el escudo de cada equipo")

    strategy = _canonical_xg()
    xg_values = strategy.predict(events)
    xg_by_event = {
        event.event_id: float(xg)
        for event, xg in zip(events, xg_values, strict=True)
    }
    if source == "position":
        from lpf.analytics.analysis.xt_surface import fit_xt_surface
        from lpf.analytics.models.store import ensure_xt

        surface = ensure_xt(lambda: fit_xt_surface()[0])
        situations = position_situations(events, surface, xg_by_event)
    else:
        from lpf.analytics.analysis.action_xt_chains import isolate_chains, score_actions
        from lpf.analytics.analysis.action_xt_fit import fit_action_xt
        from lpf.analytics.models.store import ensure_action_xt

        model = ensure_action_xt(lambda: fit_action_xt()[0])
        chains = isolate_chains(
            events,
            match_id=meta.match_id,
            torneo=meta.torneo,
            fecha=meta.kickoff_date,
            xg_by_event=xg_by_event,
            anio=meta.anio,
        )
        score_actions(model, chains)
        situations = action_situations(chains)
    return momentum_result(
        events,
        situations,
        home_id=home_id,
        away_id=away_id,
        home_slug=home_slug,
        away_slug=away_slug,
        source=source,
        anio=anio,
        torneo=torneo,
        fecha=meta.jornada,
    )


def position_situations(
    events: list[CanonicalEvent],
    surface: ThreatSurface,
    xg_by_event: dict[str, float],
) -> list[Situation]:
    """Open-play zone value, or packaged xG for an open-play shot."""
    situations: list[Situation] = []
    for event in events:
        if event.type_name == "pass" and not event.from_set_piece and event.located and event.team_id:
            if event.outcome == "success":
                if event.end_x is None or event.end_y is None:
                    continue
                zone = zone_index(event.end_x, event.end_y)
                origin = zone_index(event.x, event.y)
                if zone is None or origin is None:
                    continue
            else:
                zone = zone_index(event.x, event.y)
                if zone is None:
                    continue
            situations.append((event.period, int(event.minute), event.team_id, float(surface.xt[zone])))
        elif (
            event.type_name == "shot"
            and not event.own_goal
            and event.outcome != "own_goal"
            and event.shot_situation in _OPEN_SHOTS
            and event.located
            and event.team_id
            and zone_index(event.x, event.y) is not None
        ):
            situations.append(
                (
                    event.period,
                    int(event.minute),
                    event.team_id,
                    float(xg_by_event.get(event.event_id, 0.0)),
                )
            )
    situations.extend(_carry_situations(events, surface))
    return situations


def action_situations(chains: list) -> list[Situation]:
    """Pass threat, carry threat of at least five metres, and the shot's xG."""
    situations: list[Situation] = []
    for chain in chains:
        for action in chain.actions:
            if action.kind == "pass":
                value = float(action.threat)
            elif action.kind == "carry":
                distance = math.hypot(action.x1 - action.x0, action.y1 - action.y0)
                if distance < _MIN_CARRY_M:
                    continue
                value = float(action.threat)
            elif action.kind == "shot":
                value = float(action.xg_pred)
            else:
                continue
            situations.append((int(chain.start_period), int(action.minute), chain.team_id, value))
    return situations


def momentum_result(
    events: list[CanonicalEvent],
    situations: list[Situation],
    *,
    home_id: str,
    away_id: str,
    home_slug: str,
    away_slug: str,
    source: str,
    anio: int,
    torneo: str,
    fecha: str,
) -> MatchMomentumResultDict:
    """Unsmoothed home-minus-away series. Each half starts from zero."""
    goals = _goals(events, home_id, away_id, home_slug, away_slug)
    periods = [
        _period(period, situations, goals, home_id, away_id)
        for period in (1, 2)
    ]
    return {
        "source": source,  # type: ignore[typeddict-item]
        "anio": anio,
        "torneo": torneo,
        "fecha": fecha,
        "home_slug": home_slug,
        "away_slug": away_slug,
        "periods": periods,
        "goals": goals,
        "score": {
            "home": sum(1 for goal in goals if goal["team"] == home_slug),
            "away": sum(1 for goal in goals if goal["team"] == away_slug),
        },
    }


def _carry_situations(
    events: list[CanonicalEvent], surface: ThreatSurface
) -> list[Situation]:
    from lpf.analytics.analysis.player_radar import ON_BALL

    ordered = sorted(events, key=lambda event: (event.period, event.minute, event.second, event.seq))
    found: list[Situation] = []
    for index, event in enumerate(ordered):
        if (
            event.type_name != "pass"
            or event.outcome != "success"
            or event.from_set_piece
            or not event.located
            or not event.player_id
            or not event.team_id
            or event.end_x is None
            or event.end_y is None
            or zone_index(event.x, event.y) is None
            or zone_index(event.end_x, event.end_y) is None
        ):
            continue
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
            zone = zone_index(nxt.x, nxt.y)
            if zone is None:
                break
            distance = math.hypot(nxt.x - event.end_x, nxt.y - event.end_y)
            if distance < _MIN_CARRY_M:
                break
            found.append((nxt.period, int(nxt.minute), event.team_id, float(surface.xt[zone])))
            break
    return found


def _goals(
    events: list[CanonicalEvent],
    home_id: str,
    away_id: str,
    home_slug: str,
    away_slug: str,
) -> list[MatchMomentumGoalDict]:
    marks: list[MatchMomentumGoalDict] = []
    slug = {home_id: home_slug, away_id: away_slug}
    for event in events:
        if event.type_name != "shot":
            continue
        if not (event.own_goal or event.outcome in {"goal", "own_goal"}):
            continue
        own = bool(event.own_goal) or event.outcome == "own_goal"
        if own:
            scorer = away_id if event.team_id == home_id else home_id if event.team_id == away_id else None
        else:
            scorer = event.team_id if event.team_id in slug else None
        if scorer is None:
            continue
        marks.append({"period": int(event.period), "minute": int(event.minute), "team": slug[scorer]})
    return marks


def _period(
    period: int,
    situations: list[Situation],
    goals: list[MatchMomentumGoalDict],
    home_id: str,
    away_id: str,
) -> MatchMomentumPeriodDict:
    present = [minute for owned, minute, _team, _value in situations if owned == period]
    present.extend(goal["minute"] for goal in goals if goal["period"] == period)
    if not present:
        start, end = (0, 45) if period == 1 else (45, 90)
        minutes = list(range(start, end + 1))
        return {"period": period, "minutes": minutes, "difference": [0.0] * len(minutes)}
    minutes = list(range(min(present), max(present) + 1))
    home_values: dict[int, list[float]] = {minute: [] for minute in minutes}
    away_values: dict[int, list[float]] = {minute: [] for minute in minutes}
    for owned, minute, team, value in situations:
        if owned != period or minute not in home_values:
            continue
        if team == home_id:
            home_values[minute].append(value)
        elif team == away_id:
            away_values[minute].append(value)
    difference = [
        _peak(home_values[minute]) - _peak(away_values[minute]) for minute in minutes
    ]
    return {"period": period, "minutes": minutes, "difference": difference}


def _peak(values: list[float]) -> float:
    if not values:
        return 0.0
    peak = max(values)
    if peak > _CAP:
        return _CAP
    return peak
