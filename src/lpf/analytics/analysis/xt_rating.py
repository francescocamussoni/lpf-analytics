"""Tournament rating from a frozen position surface.

Adaptation Notes
----------------
``credit="added"`` sums a successful open-play pass or carry only when the
zone delta is strictly positive. ``credit="net"`` sums that delta either way
and subtracts the origin value of a failed open-play pass. Minutes come from
``lineup.py``. Possession is the minutes-weighted share of
``player_radar.ON_BALL`` for the club the player represented in each match.
``equipo`` keeps only the matches in which he lined up for that club, and
the minutes, possession and sum from those matches. The surface is not
refit. See ``docs/expected_threat.md``.
"""

from __future__ import annotations

from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import ThreatSurface, format_published, zone_index
from lpf.analytics.types import XTRatingDict, XTRatingRowDict

_MINUTES = 400.0
_SELECTORS = ("partido", "rival", "fecha")
_CREDITS = frozenset({"added", "net"})


def _reject_selectors(**selectors: str | None) -> None:
    present = [name for name in _SELECTORS if selectors.get(name)]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            "analyze_xt_rating does not accept "
            f"{joined} (scope / alcance). "
            "Pass torneo and, optionally, jugador and equipo."
        )


def _teams(events: list[CanonicalEvent]) -> tuple[str, str]:
    ordered: list[str] = []
    for event in events:
        if event.type_name == "team_setup" and event.team_id and event.team_id not in ordered:
            ordered.append(event.team_id)
    home = ordered[0] if ordered else ""
    away = ordered[1] if len(ordered) > 1 else ""
    return home, away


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


def _represents(player_id: str | None, team_of: dict[str, str], club_id: str | None) -> bool:
    if not player_id:
        return False
    if club_id is None:
        return True
    return team_of.get(player_id) == club_id


def _require_credit(credit: str) -> None:
    if credit not in _CREDITS:
        raise ValueError("credit must be 'added' or 'net'")


def _signed_delta(origin: int, destination: int, surface: ThreatSurface, credit: str) -> float:
    delta = surface.xt[destination] - surface.xt[origin]
    if credit == "added":
        return max(0.0, delta)
    return delta


def _event_credit(event: CanonicalEvent, surface: ThreatSurface, credit: str) -> float:
    if (
        event.type_name != "pass"
        or event.from_set_piece
        or not event.player_id
        or not event.located
    ):
        return 0.0
    origin = zone_index(event.x, event.y)
    if origin is None:
        return 0.0
    if event.outcome == "fail":
        if credit != "net":
            return 0.0
        return -surface.xt[origin]
    if event.outcome != "success" or event.end_x is None or event.end_y is None:
        return 0.0
    destination = zone_index(event.end_x, event.end_y)
    if destination is None:
        return 0.0
    return _signed_delta(origin, destination, surface, credit)


def analyze_xt_rating(
    surface: ThreatSurface,
    *,
    torneo: str,
    jugador: str | None = None,
    credit: str = "added",
    equipo: str | None = None,
    partido: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTRatingDict:
    """Rate players in one tournament. Does not refit and does not write a file."""
    _reject_selectors(equipo=equipo, partido=partido, rival=rival, fecha=fecha)
    _require_credit(credit)
    from lpf.analytics.analysis.lineup import minutes_from_events, segment_match
    from lpf.analytics.analysis.xt_surface import iter_carries
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.data.player_registry import PlayerRegistry
    from lpf.core.coverage import Coverage

    loader = DataLoader.get_instance()
    available = loader.list_torneos()
    if torneo not in available:
        joined = ", ".join(available)
        raise ValueError(f"Unknown torneo '{torneo}'. Available tournaments: {joined}")
    matches = [
        meta
        for meta in loader.find_matches(season_slug=torneo, team=equipo)
        if meta.coverage == Coverage.complete
    ]
    if equipo and not matches:
        raise ValueError(f"No complete matches for equipo '{equipo}' in {torneo}")
    minutes: dict[str, float] = {}
    poss_num: dict[str, float] = {}
    poss_den: dict[str, float] = {}
    added: dict[str, float] = {}
    events_by_player: list[CanonicalEvent] = []
    years: set[int] = set()
    for meta in matches:
        events = loader.load_match_file(meta.file_path)
        events_by_player.extend(events)
        if meta.kickoff_date[:4].isdigit():
            years.add(int(meta.kickoff_date[:4]))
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
        shares = _possession_shares(events)
        for player_id, played_minutes in played.items():
            if played_minutes <= 0 or not _represents(player_id, team_of, club_id):
                continue
            minutes[player_id] = minutes.get(player_id, 0.0) + played_minutes
            if shares is None:
                continue
            share = shares.get(team_of.get(player_id, ""), 0.0)
            poss_num[player_id] = poss_num.get(player_id, 0.0) + share * played_minutes
            poss_den[player_id] = poss_den.get(player_id, 0.0) + played_minutes
        for event in events:
            if not _represents(event.player_id, team_of, club_id):
                continue
            delta = _event_credit(event, surface, credit)
            if delta != 0.0:
                added[event.player_id] = added.get(event.player_id, 0.0) + delta
        for carry in iter_carries(events):
            if not _represents(carry.player_id, team_of, club_id):
                continue
            delta = _signed_delta(carry.origin, carry.destination, surface, credit)
            if delta != 0.0:
                added[carry.player_id] = added.get(carry.player_id, 0.0) + delta

    registry = PlayerRegistry.get_instance()
    for year in sorted(years):
        try:
            registry.load(year)
        except FileNotFoundError:
            continue
    target: str | None = None
    if jugador:
        present = {event.player_id for event in events_by_player if event.player_id}
        if jugador in present:
            target = jugador
        else:
            target, _name = registry.resolve_jugador(jugador, events_by_player, years=years)

    rows: list[XTRatingRowDict] = []
    candidates = [target] if target else sorted(minutes)
    for player_id in candidates:
        played_minutes = minutes.get(player_id, 0.0)
        if target and played_minutes <= _MINUTES:
            scope = f" for {equipo}" if equipo else ""
            raise ValueError(
                f"Jugador '{jugador}' has {played_minutes:.0f} minutes{scope} in {torneo}; "
                f"more than {_MINUTES:.0f} are required"
            )
        if played_minutes <= _MINUTES:
            continue
        denominator = poss_den.get(player_id, 0.0)
        possession = poss_num.get(player_id, 0.0) / denominator if denominator else 0.0
        if possession <= 0:
            if target:
                raise ValueError(
                    f"Jugador '{jugador}' has no team possession in {torneo}"
                )
            continue
        xt_added = added.get(player_id, 0.0)
        rating = (xt_added / possession) * 90.0 / played_minutes
        rows.append(
            {
                "jugador_id": player_id,
                "jugador_name": registry.get_name(player_id),
                "minutes": played_minutes,
                "possession": possession,
                "xt_added": xt_added,
                "rating": rating,
                "xt_added_published": format_published(xt_added),
                "rating_published": format_published(rating),
            }
        )
    rows.sort(key=lambda item: (-item["rating"], -item["minutes"], item["jugador_id"]))
    return {
        "torneo": torneo,
        "equipo": equipo,
        "n_players": len(rows),
        "minutes_threshold": _MINUTES,
        "rows": rows,
    }
