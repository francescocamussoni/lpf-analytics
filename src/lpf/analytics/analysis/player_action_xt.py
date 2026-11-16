"""Player action xT on the twenty-cell pitch.

Passes and carries of one player credit ``threat`` to the cell they leave.
Shots stay out. The three largest actions are kept aside for the
side column. The model is the caller's; this module does not refit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from lpf.analytics.models.action_xt import ActionThreatModel
from lpf.analytics.models.pitch import (
    CENTRE_CIRCLE_RADIUS,
    CENTRE_X,
    CENTRE_Y,
    DRAWN_BOX_DEPTH,
    PITCH_LENGTH,
    PITCH_WIDTH,
)
from lpf.analytics.models.xt import format_published
from lpf.analytics.types import (
    PlayerActionXTCellDict,
    PlayerActionXTHighlightDict,
    PlayerActionXTPointDict,
    PlayerActionXTResultDict,
)

# Marks mplsoccer draws on the 105×68 pitch, not the Opta-scaled BOX_* cuts.
DRAWN_BOX_HALF_WIDTH = 20.16
DRAWN_BOX_Y_TOP = CENTRE_Y - DRAWN_BOX_HALF_WIDTH
DRAWN_BOX_Y_BOTTOM = CENTRE_Y + DRAWN_BOX_HALF_WIDTH
_OWN_FRONT = DRAWN_BOX_DEPTH
_OPP_FRONT = PITCH_LENGTH - DRAWN_BOX_DEPTH
_MID_OWN = (_OWN_FRONT + CENTRE_X) / 2.0
_MID_OPP = (CENTRE_X + _OPP_FRONT) / 2.0
_X_CUTS = (0.0, _OWN_FRONT, _MID_OWN, CENTRE_X, _MID_OPP, _OPP_FRONT, PITCH_LENGTH)
_CIRCLE_TOP = CENTRE_Y - CENTRE_CIRCLE_RADIUS
_CIRCLE_BOTTOM = CENTRE_Y + CENTRE_CIRCLE_RADIUS
_KEPT = frozenset({"pass", "carry"})
_MIN_HIGHLIGHT_METRES = 5.0

CELL_IDS: tuple[str, ...] = (
    *(f"wing-top-{index}" for index in range(6)),
    "box-own",
    *(
        f"lane-{side}-{band}"
        for band in ("above", "circle", "below")
        for side in ("own", "opp")
    ),
    "box-opp",
    *(f"wing-bottom-{index}" for index in range(6)),
)


@dataclass(frozen=True)
class PlayerAction:
    """One pass or carry already scored, in the attacking frame."""

    event_id: str
    kind: str
    x0: float
    y0: float
    x1: float
    y1: float
    threat: float
    minute: int
    fecha: str | None


def cell_id_for(x: float, y: float) -> str:
    """Cell that contains ``(x, y)`` in the attacking frame.

    Canonical ``y`` starts on the top touchline. The two outer bands use six
    columns. Each penalty area is one cell. Between them the halfway line
    and the centre circle split the middle band into six cells.
    """
    x = min(max(x, 0.0), PITCH_LENGTH)
    y = min(max(y, 0.0), PITCH_WIDTH)
    if y < DRAWN_BOX_Y_TOP or y >= DRAWN_BOX_Y_BOTTOM:
        side = "top" if y < DRAWN_BOX_Y_TOP else "bottom"
        return f"wing-{side}-{_column(x)}"
    if x < _OWN_FRONT:
        return "box-own"
    if x >= _OPP_FRONT:
        return "box-opp"
    half = "own" if x < CENTRE_X else "opp"
    if y < _CIRCLE_TOP:
        band = "above"
    elif y < _CIRCLE_BOTTOM:
        band = "circle"
    else:
        band = "below"
    return f"lane-{half}-{band}"


def cell_bounds(cell_id: str) -> tuple[float, float, float, float]:
    """Canonical rectangle ``(x0, y0, x1, y1)`` with ``y`` growing downward."""
    if cell_id == "box-own":
        return (0.0, DRAWN_BOX_Y_TOP, _OWN_FRONT, DRAWN_BOX_Y_BOTTOM)
    if cell_id == "box-opp":
        return (_OPP_FRONT, DRAWN_BOX_Y_TOP, PITCH_LENGTH, DRAWN_BOX_Y_BOTTOM)
    if cell_id.startswith("wing-"):
        _, side, index_text = cell_id.split("-")
        index = int(index_text)
        if index < 0 or index >= 6 or side not in {"top", "bottom"}:
            raise ValueError(f"unknown cell {cell_id!r}")
        y0, y1 = (0.0, DRAWN_BOX_Y_TOP) if side == "top" else (DRAWN_BOX_Y_BOTTOM, PITCH_WIDTH)
        return (_X_CUTS[index], y0, _X_CUTS[index + 1], y1)
    parts = cell_id.split("-")
    if len(parts) != 3 or parts[0] != "lane":
        raise ValueError(f"unknown cell {cell_id!r}")
    _, side, band = parts
    if side not in {"own", "opp"} or band not in {"above", "circle", "below"}:
        raise ValueError(f"unknown cell {cell_id!r}")
    x0 = _OWN_FRONT if side == "own" else CENTRE_X
    x1 = CENTRE_X if side == "own" else _OPP_FRONT
    if band == "above":
        y0, y1 = DRAWN_BOX_Y_TOP, _CIRCLE_TOP
    elif band == "circle":
        y0, y1 = _CIRCLE_TOP, _CIRCLE_BOTTOM
    else:
        y0, y1 = _CIRCLE_BOTTOM, DRAWN_BOX_Y_BOTTOM
    return (x0, y0, x1, y1)


def _column(x: float) -> int:
    last = len(_X_CUTS) - 2
    for index in range(last + 1):
        if x < _X_CUTS[index + 1] or index == last:
            return index
    return last


def _fecha_visible(fecha: str | None) -> str:
    if fecha and fecha.startswith("fecha-") and fecha[6:].isdigit():
        return f"fecha {int(fecha[6:])}"
    return fecha or ""


def _highlight_label(scope: str, minute: int, fecha: str | None) -> str:
    if scope == "match":
        return f"Minuto {minute}"
    visible = _fecha_visible(fecha)
    if visible:
        return f"{visible} · minuto {minute}"
    return f"minuto {minute}"


def _displacement(action: PlayerAction) -> float:
    return math.hypot(action.x1 - action.x0, action.y1 - action.y0)


def pack_player_actions(
    actions: list[PlayerAction],
    *,
    scope: str,
    equipo: str,
    anio: int,
    torneo: str,
    jugador_id: str,
    jugador_name: str,
    n_matches: int,
    rival: str | None = None,
    fecha: str | None = None,
    possession: float | None = None,
) -> PlayerActionXTResultDict:
    """Credit each kept action once, where it starts, and lift the top three."""
    kept = [action for action in actions if action.kind in _KEPT]
    totals = {cell_id: 0.0 for cell_id in CELL_IDS}
    points: list[PlayerActionXTPointDict] = []
    for action in kept:
        totals[cell_id_for(action.x0, action.y0)] += float(action.threat)
        points.append({"x": action.x0, "y": action.y0})
    cells: list[PlayerActionXTCellDict] = [
        {
            "cell_id": cell_id,
            "threat": totals[cell_id],
            "threat_published": format_published(totals[cell_id]),
        }
        for cell_id in CELL_IDS
    ]
    long_enough = [
        action for action in kept if _displacement(action) >= _MIN_HIGHLIGHT_METRES
    ]
    ranked = sorted(
        long_enough, key=lambda action: (-action.threat, action.minute, action.event_id)
    )
    highlights: list[PlayerActionXTHighlightDict] = [
        {
            "x0": action.x0,
            "y0": action.y0,
            "x1": action.x1,
            "y1": action.y1,
            "threat": float(action.threat),
            "threat_published": format_published(action.threat),
            "minute": action.minute,
            "fecha": action.fecha,
            "label": _highlight_label(scope, action.minute, action.fecha),
            "kind": action.kind,
        }
        for action in ranked[:3]
    ]
    threat = float(sum(action.threat for action in kept))
    per_match = threat / n_matches if n_matches else 0.0
    club_share = possession if scope == "tournament" else None
    adjusted = None
    if club_share is not None and club_share > 0.0 and n_matches:
        adjusted = per_match / club_share
    return {
        "scope": scope,
        "equipo": equipo,
        "rival": rival if scope == "match" else None,
        "fecha": fecha if scope == "match" else None,
        "anio": anio,
        "torneo": torneo,
        "jugador_id": jugador_id,
        "jugador_name": jugador_name,
        "n_matches": n_matches,
        "n_actions": len(kept),
        "threat": threat,
        "threat_published": format_published(threat),
        "possession": club_share,
        "threat_per_match": per_match,
        "threat_per_match_possession": adjusted,
        "cells": cells,
        "points": points,
        "highlights": highlights,
    }


def analyze_player_action_xt(
    model: ActionThreatModel,
    *,
    anio: int,
    torneo: str,
    equipo: str,
    jugador: str,
    rival: str | None = None,
    fecha: str | None = None,
    partido: str | None = None,
) -> PlayerActionXTResultDict:
    """Sum one player's pass and carry threat. Does not refit or write a file."""
    if partido is not None:
        raise ValueError("analyze_player_action_xt does not accept partido (scope / alcance)")
    if not equipo:
        raise ValueError("player action xT requires equipo")
    if not jugador:
        raise ValueError("player action xT requires jugador")

    from lpf.analytics.analysis.action_xt_chains import (
        _chain_matches_club,
        _resolve_chain_scope,
        _resolve_club_id,
        isolate_chains,
        score_actions,
    )
    from lpf.analytics.analysis.player_radar import ON_BALL
    from lpf.analytics.analysis.xt_surface import _canonical_xg
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.data.player_registry import PlayerRegistry
    from lpf.core.coverage import Coverage

    scope = _resolve_chain_scope(
        anio=anio, torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    loader = DataLoader.get_instance()
    if scope == "match":
        assert rival is not None
        matches = [
            loader.resolve_fixture(
                anio=str(anio),
                torneo=torneo,
                equipo=equipo,
                rival=rival,
                fecha=fecha,
            )
        ]
    else:
        matches = loader.find_matches(anio=str(anio), torneo=torneo, team=equipo)

    seen: set[str] = set()
    unique = []
    for meta in matches:
        if meta.coverage != Coverage.complete or meta.match_id in seen:
            continue
        seen.add(meta.match_id)
        unique.append(meta)

    loaded = [(meta, loader.load_full_match_events(meta)) for meta in unique]
    years = {
        int(meta.kickoff_date[:4])
        for meta, _events in loaded
        if len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit()
    }
    if str(anio).isdigit():
        years.add(int(anio))
    events = [event for _meta, match_events in loaded for event in match_events]
    registry = PlayerRegistry.get_instance()
    jugador_id, jugador_name = registry.resolve_jugador(
        jugador, events, years=years or None
    )

    strategy = _canonical_xg()
    selected: list[PlayerAction] = []
    club_on_ball = 0
    on_ball_total = 0
    for meta, match_events in loaded:
        xg_values = strategy.predict(match_events)
        xg_by_event = {
            event.event_id: float(xg)
            for event, xg in zip(match_events, xg_values, strict=True)
        }
        chains = isolate_chains(
            match_events,
            match_id=meta.match_id,
            torneo=meta.torneo,
            fecha=meta.kickoff_date,
            xg_by_event=xg_by_event,
            anio=meta.anio,
        )
        score_actions(model, chains)
        club_id = _resolve_club_id(loader, meta, equipo)
        if scope == "tournament":
            for event in match_events:
                if event.type_name in ON_BALL and event.team_id:
                    on_ball_total += 1
                    if club_id is not None and event.team_id == club_id:
                        club_on_ball += 1
        for chain in chains:
            if not _chain_matches_club(chain, equipo, resolved_team_id=club_id):
                continue
            for action in chain.actions:
                if action.player_id != jugador_id or action.kind not in _KEPT:
                    continue
                selected.append(
                    PlayerAction(
                        event_id=action.event_id,
                        kind=action.kind,
                        x0=action.x0,
                        y0=action.y0,
                        x1=action.x1,
                        y1=action.y1,
                        threat=float(action.threat),
                        minute=int(action.minute),
                        fecha=meta.jornada,
                    )
                )
    match_fecha = unique[0].jornada if scope == "match" and unique else None
    possession = (club_on_ball / on_ball_total) if scope == "tournament" and on_ball_total else None
    return pack_player_actions(
        selected,
        scope=scope,
        equipo=equipo,
        anio=anio,
        torneo=torneo,
        jugador_id=jugador_id,
        jugador_name=jugador_name,
        n_matches=len(unique),
        rival=rival if scope == "match" else None,
        fecha=match_fecha,
        possession=possession,
    )
