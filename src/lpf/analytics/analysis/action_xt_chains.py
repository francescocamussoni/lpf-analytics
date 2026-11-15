"""Possession chains and rankings for action-based expected threat.

Adaptation Notes
----------------
Open-play only. Cuts on team change, foul, shot, period change, or failed
pass that transfers to the other team. Packaged xG labels shot endings.
Carries reuse ``iter_carries``. Attack-right plotting is left to viz.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from lpf.analytics.analysis.action_xt_features import (
    FEATURE_NAMES,
    PassType,
    action_feature_row,
    end_coords,
    pass_type_for_event,
    score_state,
)
from lpf.analytics.models.action_xt import ActionThreatModel
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import GOAL_X, GOAL_Y
from lpf.analytics.models.xt import format_published
from lpf.analytics.types import ActionXTChainRowDict, ActionXTChainsResultDict

_ON_BALL_CUT = frozenset({"pass", "shot", "take_on", "clearance", "tackle", "interception"})
# Drop zone-matched carries with no real displacement (they inflate danger / counts).
_MIN_CARRY_METRES = 0.5


@dataclass
class ValuedAction:
    """One scored action inside a chain."""

    event_id: str
    seq: int
    kind: str
    pass_type: PassType | str
    player_id: str | None
    x0: float
    y0: float
    x1: float
    y1: float
    score_state: str
    shot_prob: float
    xg_pred: float
    threat: float
    outcome: str | None = None
    features: dict[str, float] = field(default_factory=dict)
    minute: int = 0
    second: int = 0


@dataclass
class PossessionChain:
    """Open-play possession chain for one club."""

    chain_id: str
    match_id: str
    torneo: str
    team_id: str
    home_team_id: str
    away_team_id: str
    fecha: str | None
    start_minute: int
    start_period: int
    shot_end: bool
    goal_end: bool
    shot_xg: float
    anio: str = ""
    actions: list[ValuedAction] = field(default_factory=list)

    @property
    def danger(self) -> float:
        total = sum(action.threat for action in self.actions if action.kind != "shot")
        if self.shot_end:
            total += self.shot_xg
        return float(total)

    @property
    def player_ids(self) -> list[str]:
        seen: list[str] = []
        for action in self.actions:
            if action.player_id and action.player_id not in seen:
                seen.append(action.player_id)
        return seen


def _teams(events: list[CanonicalEvent]) -> tuple[str, str]:
    ordered: list[str] = []
    for event in events:
        if event.type_name == "team_setup" and event.team_id and event.team_id not in ordered:
            ordered.append(event.team_id)
    home = ordered[0] if ordered else ""
    away = ordered[1] if len(ordered) > 1 else ""
    return home, away


def _is_open_pass(event: CanonicalEvent) -> bool:
    return (
        event.type_name == "pass"
        and not event.from_set_piece
        and event.located
        and end_coords(event) is not None
    )


def _is_open_shot(event: CanonicalEvent) -> bool:
    return (
        event.type_name == "shot"
        and not event.own_goal
        and event.shot_situation in {"open_play", "fast_break", None}
        and event.located
    )


def _goal_increments(event: CanonicalEvent) -> tuple[str | None, int]:
    if event.type_name != "shot" or event.outcome != "goal" or event.own_goal:
        return None, 0
    return event.team_id, 1


def isolate_chains(
    events: list[CanonicalEvent],
    *,
    match_id: str,
    torneo: str,
    fecha: str | None,
    xg_by_event: dict[str, float],
    anio: str = "",
) -> list[PossessionChain]:
    """Isolate open-play chains and attach packaged xG on shot endings."""
    home, away = _teams(events)
    goals = {home: 0, away: 0}
    chains: list[PossessionChain] = []
    current: PossessionChain | None = None
    chain_index = 0
    cum_dx = 0.0
    prev_type: PassType | None = None

    def close() -> None:
        nonlocal current, cum_dx, prev_type
        if current is not None and current.actions:
            chains.append(current)
        current = None
        cum_dx = 0.0
        prev_type = None

    for event in events:
        team_goal, delta = _goal_increments(event)
        if team_goal and team_goal in goals:
            # score updates after the action that scored is processed below
            pass

        if event.type_name in {"period_start", "period_end"}:
            close()
            continue
        if event.type_name == "foul":
            close()
            continue

        gf = goals.get(event.team_id, 0)
        ga = goals.get(home if event.team_id == away else away, 0)
        state = score_state(gf, ga)

        if _is_open_pass(event):
            ends = end_coords(event)
            assert ends is not None
            x1, y1 = ends
            ptype = pass_type_for_event(event)
            if current is None or current.team_id != event.team_id:
                close()
                chain_index += 1
                current = PossessionChain(
                    chain_id=f"{match_id}:{chain_index}",
                    match_id=match_id,
                    torneo=torneo,
                    team_id=event.team_id,
                    home_team_id=home,
                    away_team_id=away,
                    fecha=fecha,
                    start_minute=event.minute,
                    start_period=event.period,
                    shot_end=False,
                    goal_end=False,
                    shot_xg=0.0,
                    anio=anio,
                )
            feats = action_feature_row(
                x0=event.x,
                y0=event.y,
                x1=x1,
                y1=y1,
                pass_type=ptype,
                event=event,
                state=state,
                chain_length=len(current.actions) + 1,
                cum_dx=cum_dx,
                prev_pass_type=prev_type,
            )
            current.actions.append(
                ValuedAction(
                    event_id=event.event_id,
                    seq=event.seq,
                    kind="pass",
                    pass_type=ptype,
                    player_id=event.player_id,
                    x0=event.x,
                    y0=event.y,
                    x1=x1,
                    y1=y1,
                    score_state=state,
                    shot_prob=0.0,
                    xg_pred=0.0,
                    threat=0.0,
                    outcome=event.outcome,
                    features=feats,
                    minute=int(event.minute),
                    second=int(event.second),
                )
            )
            cum_dx += x1 - event.x
            prev_type = ptype
            if event.outcome == "fail":
                close()
            continue

        if _is_open_shot(event):
            if current is None or current.team_id != event.team_id:
                close()
                chain_index += 1
                current = PossessionChain(
                    chain_id=f"{match_id}:{chain_index}",
                    match_id=match_id,
                    torneo=torneo,
                    team_id=event.team_id,
                    home_team_id=home,
                    away_team_id=away,
                    fecha=fecha,
                    start_minute=event.minute,
                    start_period=event.period,
                    shot_end=False,
                    goal_end=False,
                    shot_xg=0.0,
                    anio=anio,
                )
            xg = float(xg_by_event.get(event.event_id, 0.0))
            current.shot_end = True
            current.goal_end = event.outcome == "goal"
            current.shot_xg = xg
            current.actions.append(
                ValuedAction(
                    event_id=event.event_id,
                    seq=event.seq,
                    kind="shot",
                    pass_type="none",
                    player_id=event.player_id,
                    x0=event.x,
                    y0=event.y,
                    x1=GOAL_X,
                    y1=GOAL_Y,
                    score_state=state,
                    shot_prob=1.0,
                    xg_pred=xg,
                    threat=xg,
                    outcome=event.outcome,
                    minute=int(event.minute),
                    second=int(event.second),
                )
            )
            if team_goal and team_goal in goals:
                goals[team_goal] += delta
            close()
            continue

        if event.type_name in _ON_BALL_CUT and event.team_id and current is not None:
            if event.team_id != current.team_id:
                close()

        if team_goal and team_goal in goals and event.type_name == "shot":
            # already handled for open shots; keep goals in sync for others
            if not _is_open_shot(event):
                goals[team_goal] += delta

    close()

    # attach carries between successive same-team valued actions
    from lpf.analytics.analysis.xt_surface import iter_carries

    carries = iter_carries(events)
    if not carries:
        return chains
    # Map carry into chain by matching origin action end ≈ carry start zone
    for chain in chains:
        inserts: list[tuple[int, ValuedAction]] = []
        for carry in carries:
            if not carry.player_id:
                continue
            for index, action in enumerate(chain.actions):
                if action.kind != "pass" or action.outcome != "success":
                    continue
                # crude spatial match via zone equality
                from lpf.analytics.models.xt import zone_index as zidx

                end_z = zidx(action.x1, action.y1)
                if end_z is None or end_z != carry.origin:
                    continue
                # next action same team after this pass
                nxt = None
                for later in chain.actions[index + 1 :]:
                    nxt = later
                    break
                if nxt is None:
                    continue
                start_z = zidx(nxt.x0, nxt.y0)
                if start_z != carry.destination:
                    continue
                # recover metre coords from next start / pass end
                x0, y0 = action.x1, action.y1
                x1, y1 = nxt.x0, nxt.y0
                if float(np.hypot(x1 - x0, y1 - y0)) < _MIN_CARRY_METRES:
                    continue
                feats = action_feature_row(
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    pass_type="carry",
                    event=None,
                    state=action.score_state,  # type: ignore[arg-type]
                    chain_length=index + 2,
                    cum_dx=x1 - x0,
                    prev_pass_type=action.pass_type if action.pass_type != "none" else None,  # type: ignore[arg-type]
                )
                inserts.append(
                    (
                        index + 1,
                        ValuedAction(
                            event_id=f"{action.event_id}:carry",
                            seq=action.seq,
                            kind="carry",
                            pass_type="carry",
                            player_id=carry.player_id,
                            x0=x0,
                            y0=y0,
                            x1=x1,
                            y1=y1,
                            score_state=action.score_state,
                            shot_prob=0.0,
                            xg_pred=0.0,
                            threat=0.0,
                            features=feats,
                            # Mid-chain carry: clock between the bounding events.
                            minute=int(action.minute),
                            second=int(action.second),
                        ),
                    )
                )
                break
        for offset, (at, valued) in enumerate(inserts):
            chain.actions.insert(at + offset, valued)
    return chains


def score_actions(model: ActionThreatModel, chains: list[PossessionChain]) -> None:
    """Fill shot_prob / xg_pred / threat for pass and carry rows in place."""
    rows: list[list[float]] = []
    refs: list[ValuedAction] = []
    for chain in chains:
        for action in chain.actions:
            if action.kind not in {"pass", "carry"} or not action.features:
                continue
            rows.append([action.features[name] for name in model.feature_names])
            refs.append(action)
    if not rows:
        return
    matrix = np.asarray(rows, dtype=float)
    proba = model.shot_classifier.predict_proba(matrix)[:, 1]
    xg_hat = model.xg_regressor.predict(matrix)
    for action, p, xg in zip(refs, proba, xg_hat, strict=True):
        action.shot_prob = float(p)
        action.xg_pred = float(max(0.0, xg))
        action.threat = action.shot_prob * action.xg_pred


def _reject_fit_selectors(**selectors: str | None) -> None:
    present = [name for name, value in selectors.items() if value]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            f"fit_action_xt / chain builders do not accept {joined} (scope / alcance)"
        )


def _resolve_chain_scope(
    *,
    anio: int | None,
    torneo: str | None,
    equipo: str | None,
    rival: str | None,
    fecha: str | None,
) -> str:
    if rival is not None:
        if anio is None or not torneo or not equipo:
            raise ValueError("match scope requires anio, torneo, equipo and rival")
        return "match"
    if fecha is not None:
        raise ValueError("fecha solo acota el cruce; indicá rival")
    if anio is None or not torneo:
        raise ValueError("tournament scope requires anio and torneo")
    return "tournament"


def list_ranked_chains(
    model: ActionThreatModel,
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    n: int = 10,
    goal_end: bool | None = None,
) -> list[PossessionChain]:
    """Return scored chains ranked by danger (full objects for plotting)."""
    if n <= 0:
        raise ValueError("n must be a positive integer")
    scope = _resolve_chain_scope(
        anio=anio, torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )

    from lpf.analytics.analysis.xt_surface import _canonical_xg
    from lpf.analytics.data.loader import DataLoader
    from lpf.core.coverage import Coverage

    loader = DataLoader.get_instance()
    strategy = _canonical_xg()
    if scope == "match":
        assert anio is not None and torneo and equipo and rival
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
        assert anio is not None and torneo
        matches = loader.find_matches(anio=str(anio), torneo=torneo, team=equipo)

    complete = [meta for meta in matches if meta.coverage == Coverage.complete]
    seen: set[str] = set()
    unique = []
    for meta in complete:
        if meta.match_id in seen:
            continue
        seen.add(meta.match_id)
        unique.append(meta)

    ranked = _collect_scored_chains(
        model,
        unique,
        club_filter=equipo,
        loader=loader,
        strategy=strategy,
        goal_end=goal_end,
    )
    return ranked[:n]


def analyze_action_xt_chains(
    model: ActionThreatModel,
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
) -> ActionXTChainsResultDict:
    """Rank the most dangerous open-play chains. Does not refit or write files."""
    if jugador is not None:
        raise ValueError("analyze_action_xt_chains does not accept jugador (scope / alcance)")
    if partido is not None:
        raise ValueError("analyze_action_xt_chains does not accept partido (scope / alcance)")
    scope = _resolve_chain_scope(
        anio=anio, torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    top = list_ranked_chains(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        n=n,
        goal_end=goal_end,
    )
    rows: list[ActionXTChainRowDict] = [
        {
            "chain_id": chain.chain_id,
            "match_id": chain.match_id,
            "torneo": chain.torneo,
            "team_id": chain.team_id,
            "start_minute": chain.start_minute,
            "danger": chain.danger,
            "danger_published": format_published(chain.danger),
            "shot_end": chain.shot_end,
            "goal_end": chain.goal_end,
            "player_ids": chain.player_ids,
        }
        for chain in top
    ]
    return {
        "scope": scope,
        "n_requested": n,
        "n_returned": len(rows),
        "chains": rows,
    }


def _collect_scored_chains(
    model: ActionThreatModel,
    matches: list[Any],
    *,
    club_filter: str | None,
    loader: Any,
    strategy: Any,
    goal_end: bool | None = None,
) -> list[PossessionChain]:
    ranked: list[PossessionChain] = []
    for meta in matches:
        events = loader.load_full_match_events(meta)
        xg_values = strategy.predict(events)
        xg_by_event = {
            event.event_id: float(xg)
            for event, xg in zip(events, xg_values, strict=True)
        }
        chains = isolate_chains(
            events,
            match_id=meta.match_id,
            torneo=meta.torneo,
            fecha=meta.kickoff_date,
            xg_by_event=xg_by_event,
            anio=meta.anio,
        )
        score_actions(model, chains)
        club_id = None
        if club_filter:
            club_id = _resolve_club_id(loader, meta, club_filter)
        for chain in chains:
            if club_filter and not _chain_matches_club(
                chain, club_filter, resolved_team_id=club_id
            ):
                continue
            if goal_end is True and not chain.goal_end:
                continue
            if goal_end is False and chain.goal_end:
                continue
            ranked.append(chain)
    ranked.sort(key=lambda c: (-c.danger, c.start_minute, c.chain_id))
    return ranked


def _resolve_club_id(loader: Any, meta: Any, club: str) -> str | None:
    """Resolve an equipo slug to Opta team_id for one match, if possible."""
    resolve = getattr(loader, "team_id_for_match", None)
    if not callable(resolve):
        return None
    try:
        return resolve(meta, club)
    except Exception:
        return None


def _chain_matches_club(
    chain: PossessionChain,
    club: str,
    *,
    resolved_team_id: str | None = None,
) -> bool:
    """Match equipo slug or raw team_id to the chain owner."""
    if chain.team_id == club:
        return True
    if resolved_team_id is not None and chain.team_id == resolved_team_id:
        return True
    # slug heuristics: home-fc / away-fc fixtures use t-home / t-away
    slug = club.lower().replace("_", "-")
    if slug in {"home-fc", "home"} and chain.team_id == chain.home_team_id:
        return True
    if slug in {"away-fc", "away"} and chain.team_id == chain.away_team_id:
        return True
    return False


def get_chain_by_rank(
    model: ActionThreatModel,
    *,
    rank: int,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    n: int = 10,
    goal_end: bool | None = None,
) -> PossessionChain:
    """Return the 1-based ranked chain object for plotting."""
    if rank <= 0:
        raise ValueError("rank must be >= 1")
    ranked = list_ranked_chains(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        n=max(n, rank),
        goal_end=goal_end,
    )
    if rank > len(ranked):
        raise ValueError(f"no chain at rank {rank}")
    return ranked[rank - 1]


__all__ = [
    "PossessionChain",
    "ValuedAction",
    "analyze_action_xt_chains",
    "get_chain_by_rank",
    "isolate_chains",
    "list_ranked_chains",
    "score_actions",
]
