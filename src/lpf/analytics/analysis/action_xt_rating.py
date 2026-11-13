"""Player rankings for action-based expected threat.

Adaptation Notes
----------------
Credits every open-play pass/carry (success or fail) plus packaged xG of
open-play shots. Tournament: >400 minutes, possession-adjusted per 90.
Match: raw sum. ``jugador_name`` is the squad ``matchName`` for the season
year (falls back to the Opta id when the squad file has no row). Distinct
from position xT rating.
"""

from __future__ import annotations

from lpf.analytics.analysis.action_xt_chains import (
    _chain_matches_club,
    isolate_chains,
    score_actions,
)
from lpf.analytics.models.action_xt import ActionThreatModel
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import format_published
from lpf.analytics.types import ActionXTRatingDict, ActionXTRatingRowDict
from lpf.core.coverage import Coverage

_MINUTES = 400.0


def _teams(events: list[CanonicalEvent]) -> tuple[str, str]:
    ordered: list[str] = []
    for event in events:
        if event.type_name == "team_setup" and event.team_id and event.team_id not in ordered:
            ordered.append(event.team_id)
    home = ordered[0] if ordered else ""
    away = ordered[1] if len(ordered) > 1 else ""
    return home, away


def _player_display_names(player_ids: set[str], *, torneo: str, kickoff_years: set[int]) -> dict[str, str]:
    """Resolve Opta ids to squad ``matchName`` for the season and kickoff years."""
    from lpf.analytics.data.player_registry import PlayerRegistry
    from lpf.analytics.naming import year_from_torneo

    registry = PlayerRegistry.get_instance()
    years = set(kickoff_years)
    season_year = year_from_torneo(torneo)
    if season_year is not None:
        years.add(season_year)
    for year in sorted(years):
        try:
            registry.load(year)
        except (FileNotFoundError, ValueError, OSError):
            continue
    return {player_id: registry.get_name(player_id) for player_id in player_ids}


def _possession_shares(events: list[CanonicalEvent]) -> dict[str, float] | None:
    from lpf.analytics.analysis.player_radar import ON_BALL

    counts: dict[str, int] = {}
    total = 0
    for event in events:
        if event.type_name in ON_BALL and event.team_id:
            counts[event.team_id] = counts.get(event.team_id, 0) + 1
            total += 1
    if total == 0:
        return None
    return {team: count / total for team, count in counts.items()}


def analyze_action_xt_rating(
    model: ActionThreatModel,
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
) -> ActionXTRatingDict:
    """Rate players by action threat. Does not refit or write a file."""
    if partido is not None:
        raise ValueError("analyze_action_xt_rating does not accept partido (scope / alcance)")
    if rival is not None:
        if anio is None or not torneo or not equipo:
            raise ValueError("match scope requires anio, torneo, equipo and rival")
        scope = "match"
        threshold = 0.0
    else:
        if fecha is not None:
            raise ValueError("fecha solo acota el cruce; indicá rival")
        if anio is None or not torneo:
            raise ValueError("tournament scope requires anio and torneo")
        scope = "tournament"
        threshold = _MINUTES

    from lpf.analytics.analysis.lineup import minutes_from_events, segment_match
    from lpf.analytics.analysis.xt_surface import _packaged_xg
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    strategy = _packaged_xg()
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

    threat: dict[str, float] = {}
    minutes: dict[str, float] = {}
    poss_num: dict[str, float] = {}
    poss_den: dict[str, float] = {}
    clubs: dict[str, str] = {}
    kickoff_years: set[int] = set()

    for meta in unique:
        if meta.kickoff_date[:4].isdigit():
            kickoff_years.add(int(meta.kickoff_date[:4]))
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
        )
        score_actions(model, chains)
        shares = _possession_shares(events)
        home, away = _teams(events)
        club_id = loader.team_id_for_match(meta, equipo) if equipo else None
        played = minutes_from_events(
            events,
            match_id=meta.match_id,
            kickoff_date=meta.kickoff_date,
            home_team_id=home,
            away_team_id=away,
        )
        segments = segment_match(
            events,
            match_id=meta.match_id,
            kickoff_date=meta.kickoff_date,
            home_team_id=home,
            away_team_id=away,
        )
        team_of: dict[str, str] = {}
        for segment in segments:
            for player_id in segment.home_player_ids:
                team_of[player_id] = segment.home_team_id
            for player_id in segment.away_player_ids:
                team_of[player_id] = segment.away_team_id

        for chain in chains:
            if equipo and not _chain_matches_club(
                chain, equipo, resolved_team_id=club_id
            ):
                continue
            for action in chain.actions:
                pid = action.player_id
                if not pid:
                    continue
                if club_id is not None and team_of.get(pid) != club_id:
                    continue
                threat[pid] = threat.get(pid, 0.0) + float(action.threat)
                clubs[pid] = team_of.get(pid, chain.team_id)

        for player_id, played_minutes in played.items():
            if played_minutes <= 0:
                continue
            if club_id is not None and team_of.get(player_id) != club_id:
                continue
            minutes[player_id] = minutes.get(player_id, 0.0) + float(played_minutes)
            if shares is None:
                continue
            share = shares.get(team_of.get(player_id, ""), 0.0)
            poss_num[player_id] = poss_num.get(player_id, 0.0) + share * float(
                played_minutes
            )
            poss_den[player_id] = poss_den.get(player_id, 0.0) + float(played_minutes)

    rows: list[ActionXTRatingRowDict] = []
    players = set(threat) | set(minutes)
    names = _player_display_names(players, torneo=torneo or "", kickoff_years=kickoff_years)
    for pid in players:
        total = threat.get(pid, 0.0)
        played_total = minutes.get(pid, 0.0)
        if scope == "tournament" and played_total <= threshold:
            continue
        den = poss_den.get(pid, 0.0)
        possession = (poss_num[pid] / den) if den > 0 else 0.0
        if scope == "tournament":
            if possession <= 0 or played_total <= 0:
                if played_total > threshold and total == 0.0:
                    rating = 0.0
                    possession = possession if possession > 0 else 1.0
                else:
                    continue
            else:
                rating = (total / possession) * 90.0 / played_total
        else:
            possession = 1.0
            rating = total
        rows.append(
            {
                "jugador_id": pid,
                "jugador_name": names.get(pid, pid),
                "equipo": clubs.get(pid),
                "minutes": played_total,
                "possession": possession,
                "threat_sum": total,
                "rating": rating,
                "rating_published": format_published(rating),
            }
        )

    rows.sort(key=lambda r: (-r["rating"], -r["minutes"], r["jugador_id"]))

    if jugador is not None:
        matched = [
            row
            for row in rows
            if jugador == row["jugador_id"]
            or jugador.lower() in row["jugador_name"].lower()
        ]
        if not matched:
            raise ValueError(
                f"jugador '{jugador}' not in action-threat rating "
                f"(need more than {threshold} minutes)"
                if scope == "tournament"
                else f"jugador '{jugador}' not found in match action-threat rating"
            )
        rows = matched[:1]

    assert torneo is not None
    return {
        "scope": scope,
        "torneo": torneo,
        "equipo": equipo,
        "n_players": len(rows),
        "minutes_threshold": threshold,
        "rows": rows,
    }
