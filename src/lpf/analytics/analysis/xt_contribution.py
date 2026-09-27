"""Player and team expected-threat contribution from a frozen chain.

Adaptation Notes
----------------
A valued action is only a move or a shot that entered the chain counts.
Pass value is ``xt[destination] - xt[origin]``. Shot value is that shot's
xG minus ``xt[origin]``, using the xG source recorded on the chain.
Several matches divide by matches on the pitch, not by every match in the
tournament and not by minutes. See ``docs/expected_threat.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from lpf.analytics.analysis.lineup import appeared_player_ids
from lpf.analytics.analysis.xt_chain import classify_event, strategy_for_chain
from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import ThreatChain, bin_index, format_published
from lpf.analytics.types import XTPlayerDict, XTRankingDict, XTRankingRowDict
from lpf.core.coverage import CoverageSummary


@dataclass(frozen=True)
class ValuedAction:
    """One pass or shot that entered the chain counts."""

    match_id: str
    team_id: str
    player_id: str
    kind: str
    contribution: float
    x: float
    y: float
    end_x: float | None
    end_y: float | None


def _reject(name: str, value: str | None) -> None:
    if value:
        raise ValueError(
            f"analyze expected threat does not accept {name}={value!r} (scope / alcance)"
        )


def valued_actions(
    events: list[CanonicalEvent],
    chain: ThreatChain,
    *,
    match_id: str,
    strategy: Any,
) -> list[ValuedAction]:
    """Passes in ``M`` and shots in ``S``. Other events contribute nothing."""
    shots = [event for event in events if classify_event(event) == "shot"]
    xg_values = strategy.predict(shots) if shots else []
    xg_by_id = {
        event.event_id: float(value) for event, value in zip(shots, xg_values, strict=True)
    }
    actions: list[ValuedAction] = []
    for event in events:
        kind = classify_event(event)
        if kind not in {"move", "shot"} or not event.player_id:
            continue
        origin = bin_index(event.x, event.y)
        origin_xt = chain.xt[origin]
        if kind == "move":
            assert event.end_x is not None and event.end_y is not None
            destination = bin_index(event.end_x, event.end_y)
            contribution = chain.xt[destination] - origin_xt
            end_x: float | None = event.end_x
            end_y: float | None = event.end_y
        else:
            contribution = xg_by_id[event.event_id] - origin_xt
            end_x = None
            end_y = None
        actions.append(
            ValuedAction(
                match_id=match_id,
                team_id=event.team_id,
                player_id=event.player_id,
                kind="pass" if kind == "move" else "shot",
                contribution=contribution,
                x=event.x,
                y=event.y,
                end_x=end_x,
                end_y=end_y,
            )
        )
    return actions


def _scope_matches(
    equipo: str,
    torneo: str,
    partido: str | None,
) -> list[Any]:
    loader = DataLoader.get_instance()
    loader.require_torneo(torneo)
    metas = loader.find_matches(season_slug=torneo, team=equipo)
    if partido:
        metas = [meta for meta in metas if meta.match_id == partido]
        if not metas:
            raise data_root_error(
                f"No match '{partido}' for equipo '{equipo}' in torneo '{torneo}'"
            )
    if not metas:
        raise data_root_error(f"No matches for equipo '{equipo}' in torneo '{torneo}'")
    return metas


def _team_id(loader: DataLoader, meta: Any, equipo: str) -> str:
    return loader.team_id_for_match(meta, equipo)


def _collect(
    chain: ThreatChain,
    equipo: str,
    torneo: str,
    partido: str | None,
    *,
    xg_model: Any | None,
) -> tuple[list[Any], dict[str, list[ValuedAction]], dict[str, int], CoverageSummary, Any]:
    """Return metas, actions by player, appearance counts, coverage, strategy."""
    loader = DataLoader.get_instance()
    strategy = strategy_for_chain(chain, xg_model)
    metas = _scope_matches(equipo, torneo, partido)
    coverage = loader.summarize_coverage(equipo=equipo, torneo=torneo, partido=partido)
    by_player: dict[str, list[ValuedAction]] = {}
    appearances: dict[str, int] = {}
    for meta in metas:
        team_id = _team_id(loader, meta, equipo)
        events = loader.load_full_match_events(meta)
        on_pitch = appeared_player_ids(events, team_id)
        for player_id in on_pitch:
            appearances[player_id] = appearances.get(player_id, 0) + 1
        for action in valued_actions(events, chain, match_id=meta.match_id, strategy=strategy):
            if action.team_id != team_id or action.player_id not in on_pitch:
                continue
            by_player.setdefault(action.player_id, []).append(action)
    return metas, by_player, appearances, coverage, strategy


def _ids_in_events(events: list[CanonicalEvent]) -> set[str]:
    found: set[str] = set()
    for event in events:
        if event.player_id:
            found.add(event.player_id)
        found.update(event.involved_player_ids)
    return found


def resolve_player(
    jugador: str,
    events: list[CanonicalEvent],
    years: set[int],
) -> tuple[str, str]:
    """Resolve an id that is on the pitch, or a name via the player registry."""
    registry = PlayerRegistry.get_instance()
    if jugador in _ids_in_events(events):
        name = jugador
        if years:
            try:
                name = registry.get_name(jugador, year=max(years))
            except FileNotFoundError:
                name = jugador
        return jugador, name
    try:
        return registry.resolve_jugador(jugador, events, years=years)
    except FileNotFoundError as exc:
        raise ValueError(
            f"Jugador '{jugador}' no estuvo en el campo en el alcance pedido (scope)"
        ) from exc


def _names(player_ids: set[str], events: list[CanonicalEvent], years: set[int]) -> dict[str, str]:
    return {
        player_id: resolve_player(player_id, events, years)[1] for player_id in player_ids
    }


def player_contribution(
    chain: ThreatChain,
    equipo: str,
    jugador: str,
    *,
    torneo: str,
    partido: str | None = None,
    xg_model: Any | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTPlayerDict:
    """Sum valued actions. Tournament average divides by matches on the pitch."""
    _reject("rival", rival)
    _reject("fecha", fecha)
    if not torneo or not equipo or not jugador:
        raise ValueError("analyze_xt_player requires torneo, equipo and jugador (scope)")

    loader = DataLoader.get_instance()
    metas, by_player, appearances, coverage, _strategy = _collect(
        chain, equipo, torneo, partido, xg_model=xg_model
    )
    events: list[CanonicalEvent] = []
    for meta in metas:
        events.extend(loader.load_full_match_events(meta))
    years = loader.years_for_equipo_scope(equipo, torneo=torneo, partido=partido)
    jugador_id, jugador_name = resolve_player(jugador, events, years)
    matches = appearances.get(jugador_id, 0)
    if matches == 0:
        raise ValueError(
            f"Jugador '{jugador_name}' ({jugador_id}) no estuvo en el campo "
            f"en el alcance pedido (scope)"
        )
    total = sum(action.contribution for action in by_player.get(jugador_id, []))
    average = total / matches
    scope = "match" if partido else "tournament"
    return {
        "jugador_id": jugador_id,
        "jugador_name": jugador_name,
        "total": total,
        "average": average,
        "matches": matches,
        "total_published": format_published(total),
        "average_published": format_published(average),
        "scope": scope,
        "torneo": torneo,
        "equipo": equipo,
        "partido": partido,
        "coverage": coverage,
        "xg_source": chain.xg_source,
    }


def team_ranking(
    chain: ThreatChain,
    equipo: str,
    *,
    torneo: str,
    partido: str | None = None,
    xg_model: Any | None = None,
    jugador: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTRankingDict:
    """One row per player who was on the pitch, including a zero total."""
    _reject("jugador", jugador)
    _reject("rival", rival)
    _reject("fecha", fecha)
    if not torneo or not equipo:
        raise ValueError("analyze_xt_ranking requires torneo and equipo (scope)")

    loader = DataLoader.get_instance()
    metas, by_player, appearances, coverage, _strategy = _collect(
        chain, equipo, torneo, partido, xg_model=xg_model
    )
    events: list[CanonicalEvent] = []
    for meta in metas:
        events.extend(loader.load_full_match_events(meta))
    years = loader.years_for_equipo_scope(equipo, torneo=torneo, partido=partido)
    names = _names(set(appearances), events, years)
    rows: list[XTRankingRowDict] = []
    for player_id, matches in appearances.items():
        total = sum(action.contribution for action in by_player.get(player_id, []))
        average = total / matches
        value = total if partido else average
        rows.append(
            {
                "jugador_id": player_id,
                "jugador_name": names.get(player_id, player_id),
                "total": total,
                "matches": matches,
                "average": average,
                "value": value,
                "value_published": format_published(value),
            }
        )
    rows.sort(key=lambda row: (-row["total"], -row["matches"], row["jugador_id"]))
    return {
        "scope": "match" if partido else "tournament",
        "torneo": torneo,
        "equipo": equipo,
        "partido": partido,
        "rows": rows,
        "coverage": coverage,
    }
