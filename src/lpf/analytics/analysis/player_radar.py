"""Player-tournament radar metrics from Opta canonical events.

Adaptation Notes
----------------
Ports the position-profile radar in ``radar_plot.py`` (Wyscout / StatsBomb-style)
onto Liga Profesional Opta events:

* Minutes come from ``team_setup`` plus ``player_on`` / ``player_off``, not an
  external minutes file.
* Per-90 counts are possession-adjusted while the player is on the pitch
  (on-ball events of the team / all on-ball events in that window).
* StatsBomb Pressure is not in the feed. Defensive volume uses
  ``challenge`` / ``attempted_tackle`` / ``tackle`` as **Desafíos/entradas**;
  **Recuperos post-duelo** look ahead 5 s; long balls are split by a 3 s
  duel window for the same player.
* npxG uses the canonical xG model, excluding
  penalties. xG assisted attaches to the next same-team open-play or assisted
  shot.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.data.loader import DataLoader, MatchMeta, data_root_error
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import BOX_X_MIN, BOX_Y_MAX, BOX_Y_MIN, FINAL_THIRD_X
from lpf.analytics.models.xg import ModelXGStrategy, XGStrategy
from lpf.analytics.types import PlayerRadarStatsDict, RadarAxisDict
from lpf.core.coverage import Coverage, CoverageSummary

MIN_MINUTES = 400.0
PRESSURE_WINDOW_S = 5.0
LONG_BALL_PRESSURE_S = 3.0
COHORT_SMALL = 8

ON_BALL = frozenset(
    {
        "pass",
        "take_on",
        "shot",
        "ball_touch",
        "tackle",
        "aerial",
        "interception",
        "clearance",
        "challenge",
        "fifty_fifty",
        "other_ball_contact",
        "blocked_pass",
        "good_skill",
    }
)
DUEL_LIKE = frozenset({"challenge", "attempted_tackle", "tackle", "aerial", "fifty_fifty"})
POSITION_LABELS = {
    "central": "Centrales",
    "lateral": "Laterales",
    "mediocampista": "Mediocampistas",
    "extremo_mediapunta": "Extremos / mediapuntas",
    "delantero": "Delanteros",
}

# key, label, unit (per90 | pct | rate), inverted
ProfileRow = tuple[str, str, str, bool]
PROFILES: dict[str, tuple[ProfileRow, ...]] = {
    "central": (
        ("passing_pct", "Precisión de pase", "pct", False),
        ("desafios_entradas", "Desafíos/entradas", "per90", False),
        ("faltas", "Faltas", "per90", True),
        ("tack_dribbled_pct", "%entradas vs regateado", "pct", False),
        ("tackles", "Entradas", "per90", False),
        ("interceptions", "Intercepciones", "per90", False),
        ("aerial_wins", "Duelos aéreos ganados", "per90", False),
        ("aerial_win_pct", "%aéreo", "pct", False),
        ("long_balls_duel", "Pases largos", "per90", False),
        ("long_balls_free", "Pases largos libre", "per90", False),
    ),
    "lateral": (
        ("tackles", "Entradas", "per90", False),
        ("interceptions", "Intercepciones", "per90", False),
        ("desafios_entradas", "Desafíos/entradas", "per90", False),
        ("deep_progressions", "Progresiones profundas", "per90", False),
        ("passing_pct", "Precisión de pase", "pct", False),
        ("dribbles", "Regates exitosos", "per90", False),
        ("turnovers", "Pérdidas", "per90", True),
        ("aerial_wins", "Duelos aéreos ganados", "per90", False),
        ("faltas", "Faltas", "per90", True),
        ("tack_dribbled_pct", "% entradas vs regateado", "pct", False),
    ),
    "mediocampista": (
        ("passing_pct", "Precisión de pase", "pct", False),
        ("deep_progressions", "Progresiones profundas", "per90", False),
        ("xg_assisted", "xG asistido", "per90", False),
        ("dribbles", "Regates exitosos", "per90", False),
        ("fouls_won", "Faltas recibidas", "per90", False),
        ("turnovers", "Pérdidas", "per90", True),
        ("recuperos_post_duelo", "Recuperos post-duelo", "per90", False),
        ("desafios_entradas", "Desafíos/entradas", "per90", False),
        ("tackles", "Entradas", "per90", False),
        ("interceptions", "Intercepciones", "per90", False),
    ),
    "extremo_mediapunta": (
        ("npxg", "xG (npxG)", "per90", False),
        ("shots", "Tiros", "per90", False),
        ("touches_box", "Toques en el área", "per90", False),
        ("passing_pct", "Precisión de pase", "pct", False),
        ("box_cross_pct", "% centros al área", "pct", False),
        ("op_xg_assisted", "xG asistido en juego abierto", "per90", False),
        ("fouls_won", "Faltas recibidas", "per90", False),
        ("dribbles", "Regates exitosos", "per90", False),
        ("turnovers", "Pérdidas", "per90", True),
        ("recuperos_post_duelo", "Recuperos post-duelo", "per90", False),
        ("xg_per_shot", "xG/tiro", "rate", False),
        ("assists", "Asistencias", "per90", False),
        ("key_passes", "Pases clave", "per90", False),
        ("through_balls", "Pases filtrados", "per90", False),
    ),
    "delantero": (
        ("turnovers", "Pérdidas", "per90", True),
        ("offsides", "Offsides", "per90", True),
        ("npxg", "xG (npxG)", "per90", False),
        ("goals", "Goles", "per90", False),
        ("xg_per_shot", "xG/tiro", "rate", False),
        ("shot_touch_pct", "% tiro", "pct", False),
        ("receptions_box", "Recepciones en el área", "per90", False),
        ("ground_duels", "Duelos ofensivos de piso ganados", "per90", False),
        ("dribbles", "Regates exitosos", "per90", False),
        ("aerial_wins", "Duelos aéreos ganados", "per90", False),
        ("assists", "Asistencias", "per90", False),
        ("through_balls", "Pases filtrados", "per90", False),
    ),
}


def _abs_seconds(event: CanonicalEvent) -> float:
    t = float(event.minute * 60 + event.second)
    if event.period == 2 and event.minute < 45:
        t += 45.0 * 60.0
    return t


def _in_box(x: float, y: float) -> bool:
    return x >= BOX_X_MIN and BOX_Y_MIN <= y <= BOX_Y_MAX


def _pass_success(event: CanonicalEvent) -> bool:
    if event.type_name != "pass":
        return False
    if event.outcome is None:
        return True
    return event.outcome == "success"


def _is_shot(event: CanonicalEvent) -> bool:
    return event.type_name == "shot" and not event.own_goal


@dataclass
class _Line:
    player_id: str
    team_slug: str
    team_id: str
    seconds: float = 0.0
    appearances: int = 0
    role: str | None = None
    xs: list[float] = field(default_factory=list)
    widths: list[float] = field(default_factory=list)
    counts: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    poss_team: float = 0.0
    poss_all: float = 0.0


def _clock_seconds(events: list[CanonicalEvent], team_id: str, player_id: str) -> float:
    total = 0.0
    open_t: float | None = None
    match_end = _abs_seconds(events[-1]) if events else 0.0
    for event in events:
        t = _abs_seconds(event)
        if event.type_name == "team_setup" and event.team_id == team_id:
            if player_id in event.involved_player_ids:
                open_t = t
        elif event.type_name == "player_off" and event.player_id == player_id:
            if open_t is not None:
                total += max(0.0, t - open_t)
                open_t = None
        elif event.type_name == "player_on" and event.player_id == player_id:
            open_t = t
        elif event.type_name == "period_end" and event.period == 2:
            match_end = t
            if open_t is not None:
                total += max(0.0, t - open_t)
                open_t = None
    if open_t is not None:
        total += max(0.0, match_end - open_t)
    return total


def _on_pitch_at(
    events: list[CanonicalEvent], team_id: str, player_id: str, t: float
) -> bool:
    """True if the player is on the pitch for ``team_id`` at time ``t``."""
    on = False
    for event in events:
        et = _abs_seconds(event)
        if et > t:
            break
        if event.type_name == "team_setup" and event.team_id == team_id:
            on = player_id in event.involved_player_ids
        elif event.type_name == "player_off" and event.player_id == player_id:
            on = False
        elif event.type_name == "player_on" and event.player_id == player_id:
            on = True
    return on


def _classify(role: str | None, loc_x: float, loc_width: float, cuts: dict[str, float]) -> str | None:
    if role == "Goalkeeper":
        return None
    if role == "Defender":
        return "central" if loc_width <= cuts["defender_width"] else "lateral"
    if role == "Midfielder":
        if loc_x < cuts["mid_height"] and loc_width < cuts["mid_width"]:
            return "mediocampista"
        return "extremo_mediapunta"
    if role in {"Forward", "Attacker"}:
        if loc_width > max(cuts["forward_width"], 12.0):
            return "extremo_mediapunta"
        return "delantero"
    if loc_x >= 90:
        return "delantero"
    if loc_x <= 40:
        return "central"
    return "mediocampista"


class PlayerRadarAnalyzer(BaseAnalyzer):
    """Season player radar for one club in one tournament."""

    def __init__(self, xg_strategy: XGStrategy | None = None) -> None:
        self._xg = xg_strategy

    def _resolved_xg(self) -> XGStrategy:
        if self._xg is None:
            from lpf.analytics.analysis.xg_model import fit_model
            from lpf.analytics.models.store import ensure_xg

            self._xg = ModelXGStrategy(ensure_xg(lambda: fit_model()[0]))
        return self._xg

    def run(self, *args: Any, **kwargs: Any) -> AnalysisResult:
        return self.compute(
            equipo=str(kwargs["equipo"]),
            torneo=str(kwargs["torneo"]),
            jugador=str(kwargs["jugador"]),
            coverage=kwargs["coverage"],
        )

    def compute(
        self,
        *,
        equipo: str,
        anio: int,
        torneo: str,
        jugador: str,
        coverage: CoverageSummary,
    ) -> PlayerRadarStatsDict:
        lines, unique = self._load_tournament(anio, torneo)
        from lpf.analytics.data.player_registry import PlayerRegistry

        registry = PlayerRegistry.get_instance()
        club_ids = {pid for (slug, pid) in lines if slug == equipo}
        jugador_id, jugador_name = self._resolve_club_player(
            registry, jugador, club_ids, unique.values()
        )
        cuts = self._annotate_locations(lines)
        return self._stats_for_target(
            anio=anio,
            equipo=equipo,
            torneo=torneo,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            lines=lines,
            cuts=cuts,
            coverage=coverage,
        )

    def eligible_for_club(
        self,
        *,
        anio: int,
        equipo: str,
        torneo: str,
        coverage: CoverageSummary,
    ) -> list[PlayerRadarStatsDict]:
        """One tournament pass; field players with ≥400 minutes at ``equipo``."""
        return self._eligible(anio=anio, torneo=torneo, coverage=coverage, equipo=equipo)

    def eligible_for_tournament(
        self,
        *,
        anio: int,
        torneo: str,
        coverage: CoverageSummary,
    ) -> list[PlayerRadarStatsDict]:
        """One tournament pass; field players with ≥400 minutes at any club."""
        return self._eligible(anio=anio, torneo=torneo, coverage=coverage, equipo=None)

    def _eligible(
        self,
        *,
        anio: int,
        torneo: str,
        coverage: CoverageSummary,
        equipo: str | None,
    ) -> list[PlayerRadarStatsDict]:
        from lpf.analytics.data.player_registry import PlayerRegistry

        lines, unique = self._load_tournament(anio, torneo)
        registry = PlayerRegistry.get_instance()
        years = {
            int(meta.kickoff_date[:4])
            for meta in unique.values()
            if len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit()
        }
        year_hint = max(years) if years else None
        cuts = self._annotate_locations(lines)
        rows: list[PlayerRadarStatsDict] = []
        items = [
            (slug, pid, line)
            for (slug, pid), line in lines.items()
            if equipo is None or slug == equipo
        ]
        items.sort(key=lambda item: item[2].seconds, reverse=True)
        for slug, jugador_id, _line in items:
            name = registry.get_name(jugador_id, year=year_hint)
            try:
                rows.append(
                    self._stats_for_target(
                        anio=anio,
                        equipo=slug,
                        torneo=torneo,
                        jugador_id=jugador_id,
                        jugador_name=name,
                        lines=lines,
                        cuts=cuts,
                        coverage=coverage,
                    )
                )
            except ValueError:
                continue
        return rows

    def _load_tournament(
        self, anio: int, torneo: str
    ) -> tuple[dict[tuple[str, str], _Line], dict[str, MatchMeta]]:
        loader = DataLoader.get_instance()
        loader.require_torneo(torneo, anio=str(anio))
        matches = loader.find_matches(anio=str(anio), torneo=torneo)
        if not matches:
            raise data_root_error(f"No events for torneo '{torneo}'")
        unique: dict[str, MatchMeta] = {}
        for meta in matches:
            unique.setdefault(meta.match_id, meta)
        lines: dict[tuple[str, str], _Line] = {}
        for meta in unique.values():
            events = loader.load_full_match_events(meta)
            if not events:
                continue
            slug_by_id: dict[str, str] = {}
            for slug in meta.teams:
                try:
                    slug_by_id[loader.team_id_for_match(meta, slug)] = slug
                except ValueError:
                    continue
            self._ingest_match(events, slug_by_id, lines)
        self._attach_roles(lines, unique.values())
        return lines, unique

    def _annotate_locations(self, lines: dict[tuple[str, str], _Line]) -> dict[str, float]:
        cuts = self._role_cuts(lines)
        for line in lines.values():
            loc_x = float(sum(line.xs) / len(line.xs)) if line.xs else 60.0
            loc_w = float(sum(line.widths) / len(line.widths)) if line.widths else 10.0
            line.counts["_loc_x"] = loc_x
            line.counts["_loc_w"] = loc_w
        return cuts

    def _stats_for_target(
        self,
        *,
        anio: int,
        equipo: str,
        torneo: str,
        jugador_id: str,
        jugador_name: str,
        lines: dict[tuple[str, str], _Line],
        cuts: dict[str, float],
        coverage: CoverageSummary,
    ) -> PlayerRadarStatsDict:
        incomplete = coverage.complete < coverage.total
        key = (equipo, jugador_id)
        if key not in lines:
            raise ValueError(
                f"jugador {jugador_id!r} has no minutes for equipo '{equipo}' "
                f"in torneo '{torneo}'"
            )
        target = lines[key]
        if (target.role or "") == "Goalkeeper":
            raise ValueError("arquero: los perfiles de radar de campo no cubren arqueros")
        minutes = target.seconds / 60.0
        if minutes < MIN_MINUTES:
            raise ValueError(
                f"muestra insuficiente: {minutes:.1f} minutos en '{equipo}' "
                f"(mínimo {MIN_MINUTES:.0f})"
            )
        group = _classify(
            target.role,
            float(target.counts["_loc_x"]),
            float(target.counts["_loc_w"]),
            cuts,
        )
        if group is None:
            raise ValueError("arquero: los perfiles de radar de campo no cubren arqueros")
        eligible: list[_Line] = []
        for line in lines.values():
            if line.seconds / 60.0 < MIN_MINUTES:
                continue
            g = _classify(
                line.role,
                float(line.counts["_loc_x"]),
                float(line.counts["_loc_w"]),
                cuts,
            )
            if g == group:
                eligible.append(line)
        axes = self._axes_for(target, eligible, group)
        cohort_size = len(eligible)
        return PlayerRadarStatsDict(
            scope="player-tournament",
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            position_group=group,
            position_label=POSITION_LABELS[group],
            minutes=round(minutes, 1),
            nineties=round(minutes / 90.0, 2),
            appearances=target.appearances,
            cohort_size=cohort_size,
            muestra_chica=cohort_size < COHORT_SMALL,
            coverage=coverage,
            cobertura_incompleta=incomplete,
            axes=axes,
        )

    def _attach_roles(self, lines: dict[tuple[str, str], _Line], metas: Any) -> None:
        from lpf.analytics.data.player_registry import PlayerRegistry

        years: set[int] = set()
        for meta in metas:
            if len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit():
                years.add(int(meta.kickoff_date[:4]))
        registry = PlayerRegistry.get_instance()
        for year in years or {2026}:
            try:
                registry.load(year)
            except FileNotFoundError:
                continue
            for line in lines.values():
                info = registry.get_info(line.player_id, year)
                if info and info.position:
                    line.role = str(info.position)

    def _resolve_club_player(
        self,
        registry: Any,
        jugador: str,
        club_ids: set[str],
        metas: Any,
    ) -> tuple[str, str]:
        years: set[int] = set()
        for meta in metas:
            if len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit():
                years.add(int(meta.kickoff_date[:4]))
        year_hint = max(years) if years else None
        for year in years or {2026}:
            try:
                registry.load(year)
            except FileNotFoundError:
                continue
        if jugador in club_ids:
            return jugador, registry.get_name(jugador, year=year_hint)
        query = jugador.strip().lower()
        matches: list[tuple[str, str]] = []
        seen: set[str] = set()
        for year in years or {2026}:
            for player_id in club_ids:
                if player_id in seen:
                    continue
                try:
                    info = registry.get_info(player_id, year)
                except FileNotFoundError:
                    continue
                if info is None:
                    continue
                if registry._name_matches(query, info):
                    seen.add(player_id)
                    matches.append((player_id, info.match_name or info.last_name))
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            options = ", ".join(f"{name} ({pid})" for pid, name in matches)
            raise ValueError(f"Ambiguous jugador '{jugador}'. Matches: {options}")
        raise ValueError(
            f"Jugador '{jugador}' not found in selected scope. "
            "Use an Opta player_id or a matchName from players_{year}.json"
        )

    def _role_cuts(self, lines: dict[tuple[str, str], _Line]) -> dict[str, float]:
        def median(values: list[float], default: float) -> float:
            if not values:
                return default
            ordered = sorted(values)
            mid = len(ordered) // 2
            if len(ordered) % 2:
                return ordered[mid]
            return 0.5 * (ordered[mid - 1] + ordered[mid])

        defs_w: list[float] = []
        mids_x: list[float] = []
        mids_w: list[float] = []
        fwd_w: list[float] = []
        for line in lines.values():
            loc_x = float(sum(line.xs) / len(line.xs)) if line.xs else 60.0
            loc_w = float(sum(line.widths) / len(line.widths)) if line.widths else 10.0
            role = line.role or ""
            if role == "Defender":
                defs_w.append(loc_w)
            elif role == "Midfielder":
                mids_x.append(loc_x)
                mids_w.append(loc_w)
            elif role in {"Forward", "Attacker"}:
                fwd_w.append(loc_w)
        return {
            "defender_width": median(defs_w, 12.0),
            "mid_height": median(mids_x, 60.0),
            "mid_width": median(mids_w, 14.0),
            "forward_width": median(fwd_w, 14.0),
        }

    def _ingest_match(
        self,
        events: list[CanonicalEvent],
        slug_by_id: dict[str, str],
        lines: dict[tuple[str, str], _Line],
    ) -> None:
        events = sorted(events, key=lambda item: (item.seq, _abs_seconds(item)))
        xg_map = {
            event.event_id: xg
            for event, xg in zip(
                events, self._resolved_xg().predict(events), strict=False
            )
        }
        players_by_team: dict[str, set[str]] = defaultdict(set)
        for event in events:
            if event.type_name == "team_setup":
                players_by_team[event.team_id].update(event.involved_player_ids)
            if event.player_id:
                players_by_team[event.team_id].add(event.player_id)

        live: dict[tuple[str, str], _Line] = {}
        for team_id, player_ids in players_by_team.items():
            slug = slug_by_id.get(team_id)
            if not slug:
                continue
            for player_id in player_ids:
                seconds = _clock_seconds(events, team_id, player_id)
                if seconds <= 0:
                    continue
                line = lines.setdefault(
                    (slug, player_id),
                    _Line(player_id=player_id, team_slug=slug, team_id=team_id),
                )
                line.seconds += seconds
                line.appearances += 1
                live[(team_id, player_id)] = line
        self._accumulate_match(events, live, xg_map)

    def _accumulate_match(
        self,
        events: list[CanonicalEvent],
        live: dict[tuple[str, str], _Line],
        xg_map: dict[str, float],
    ) -> None:
        n = len(events)
        on_pitch: dict[str, set[str]] = defaultdict(set)
        for i, event in enumerate(events):
            if event.type_name == "team_setup":
                on_pitch[event.team_id] = set(event.involved_player_ids)
            elif event.type_name == "player_off" and event.player_id:
                on_pitch[event.team_id].discard(event.player_id)
            elif event.type_name == "player_on" and event.player_id:
                on_pitch[event.team_id].add(event.player_id)

            if event.type_name in ON_BALL:
                for team_id, pids in on_pitch.items():
                    for pid in pids:
                        line = live.get((team_id, pid))
                        if line is None:
                            continue
                        line.poss_all += 1
                        if event.team_id == team_id:
                            line.poss_team += 1
            if (
                event.type_name == "foul"
                and i > 0
                and events[i - 1].player_id
                and events[i - 1].team_id
                and events[i - 1].team_id != event.team_id
            ):
                prev = events[i - 1]
                if prev.player_id in on_pitch.get(prev.team_id, set()):
                    line = live.get((prev.team_id, prev.player_id))
                    if line is not None:
                        line.counts["fouls_won"] += 1
            if not event.player_id:
                continue
            for team_id, pids in on_pitch.items():
                if event.player_id not in pids:
                    continue
                line = live.get((team_id, event.player_id))
                if line is None:
                    break
                if event.located and event.type_name in ON_BALL:
                    line.xs.append(event.x)
                    line.widths.append(abs(event.y - 40.0))
                self._count_event(event, events, i, n, line, team_id, xg_map)
                break

    def _count_event(
        self,
        event: CanonicalEvent,
        events: list[CanonicalEvent],
        i: int,
        n: int,
        line: _Line,
        team_id: str,
        xg_map: dict[str, float],
    ) -> None:
        if event.type_name == "pass":
            line.counts["passes"] += 1
            if _pass_success(event):
                line.counts["passes_ok"] += 1
            else:
                line.counts["turnovers"] += 1
            if event.through_ball and _pass_success(event):
                line.counts["through_balls"] += 1
            if event.assist or event.intentional_assist:
                line.counts["assists"] += 1
                nxt = self._next_shot(events, i, team_id)
                if nxt is not None and not nxt.is_penalty:
                    xg = float(xg_map.get(nxt.event_id, 0.0))
                    line.counts["xg_assisted"] += xg
                    if not event.from_set_piece:
                        line.counts["op_xg_assisted"] += xg
            nxt = self._next_shot(events, i, team_id)
            if nxt is not None:
                line.counts["key_passes"] += 1
            if (
                event.end_x is not None
                and event.located
                and _pass_success(event)
                and event.x <= FINAL_THIRD_X
                and event.end_x > FINAL_THIRD_X
            ):
                line.counts["deep_progressions"] += 1
            if event.end_x is not None and event.end_y is not None and _pass_success(event):
                if _in_box(event.end_x, event.end_y):
                    line.counts["passes_into_box"] += 1
                    if event.cross:
                        line.counts["crosses_into_box"] += 1
                    nxt_ev = events[i + 1] if i + 1 < n else None
                    if nxt_ev and nxt_ev.team_id == team_id and nxt_ev.player_id:
                        # Reception credited on the receiver's line elsewhere;
                        # if this player received, handled when they are next.
                        pass
            if event.long_ball:
                pressured = self._recent_duel(events, i, event.player_id or "")
                if pressured:
                    line.counts["long_balls_duel"] += 1
                else:
                    line.counts["long_balls_free"] += 1
            if event.located and _in_box(event.x, event.y) and event.body_part != "head":
                if _pass_success(event):
                    line.counts["touches_box"] += 1
        if _is_shot(event):
            line.counts["shots"] += 1
            line.counts["touches"] += 1
            if not event.is_penalty:
                line.counts["npxg"] += float(xg_map.get(event.event_id, 0.0))
            if event.outcome == "goal":
                line.counts["goals"] += 1
            if event.located and _in_box(event.x, event.y) and event.body_part != "head":
                line.counts["touches_box"] += 1
        if event.type_name in ON_BALL and event.type_name not in {"shot"}:
            line.counts["touches"] += 1
        if event.type_name == "take_on" and event.outcome == "success":
            line.counts["dribbles"] += 1
            if event.x > FINAL_THIRD_X:
                line.counts["ground_duels"] += 1
        if event.type_name == "fifty_fifty" and event.outcome == "success" and event.x > FINAL_THIRD_X:
            line.counts["ground_duels"] += 1
        if event.type_name == "turnover" or event.type_name == "dispossessed":
            line.counts["turnovers"] += 1
        if event.type_name in {"offside_pass", "caught_offside"}:
            line.counts["offsides"] += 1
        if event.type_name == "aerial":
            line.counts["aerials"] += 1
            if event.outcome == "success":
                line.counts["aerial_wins"] += 1
        if event.type_name == "tackle":
            line.counts["tackles_att"] += 1
            if event.outcome == "success" or event.outcome is None:
                line.counts["tackles"] += 1
            else:
                line.counts["dribbled_past"] += 1
        if event.type_name == "challenge" and event.outcome == "fail":
            line.counts["dribbled_past"] += 1
        if event.type_name == "interception":
            line.counts["interceptions"] += 1
        if event.type_name == "foul":
            line.counts["faltas"] += 1
        if event.type_name in {"challenge", "attempted_tackle", "tackle"}:
            line.counts["desafios_entradas"] += 1
            if self._regain_after(events, i, team_id):
                line.counts["recuperos_post_duelo"] += 1
        if event.type_name == "ball_touch" and event.located and _in_box(event.x, event.y):
            if event.body_part != "head":
                line.counts["touches_box"] += 1
        if i > 0 and events[i - 1].type_name == "pass" and _pass_success(events[i - 1]):
            prev = events[i - 1]
            if (
                prev.end_x is not None
                and prev.end_y is not None
                and _in_box(prev.end_x, prev.end_y)
                and prev.team_id == team_id
            ):
                line.counts["receptions_box"] += 1

    @staticmethod
    def _next_shot(
        events: list[CanonicalEvent], index: int, team_id: str
    ) -> CanonicalEvent | None:
        t0 = _abs_seconds(events[index])
        for event in events[index + 1 :]:
            if _abs_seconds(event) - t0 > 15:
                break
            if event.team_id == team_id and _is_shot(event):
                return event
        return None

    @staticmethod
    def _recent_duel(events: list[CanonicalEvent], index: int, player_id: str) -> bool:
        t0 = _abs_seconds(events[index])
        j = index - 1
        while j >= 0 and t0 - _abs_seconds(events[j]) <= LONG_BALL_PRESSURE_S:
            prev = events[j]
            if prev.player_id == player_id and prev.type_name in DUEL_LIKE:
                return True
            j -= 1
        return False

    @staticmethod
    def _regain_after(events: list[CanonicalEvent], index: int, team_id: str) -> bool:
        t0 = _abs_seconds(events[index])
        for event in events[index + 1 :]:
            if _abs_seconds(event) - t0 > PRESSURE_WINDOW_S:
                break
            if event.team_id != team_id:
                continue
            if event.type_name == "ball_recovery":
                return True
            if _pass_success(event):
                return True
        return False

    def _display_value(self, line: _Line, key: str, unit: str) -> float:
        minutes = max(line.seconds / 60.0, 1e-9)
        share = line.poss_team / line.poss_all if line.poss_all else 0.5
        share = share if share > 0 else 0.5
        if key == "passing_pct":
            att = float(line.counts.get("passes", 0.0))
            return 100.0 * float(line.counts.get("passes_ok", 0.0)) / att if att else 0.0
        if key == "tack_dribbled_pct":
            won = float(line.counts.get("tackles", 0.0))
            lost = float(line.counts.get("dribbled_past", 0.0))
            denom = won + lost
            return 100.0 * won / denom if denom else 0.0
        if key == "aerial_win_pct":
            tot = float(line.counts.get("aerials", 0.0))
            return 100.0 * float(line.counts.get("aerial_wins", 0.0)) / tot if tot else 0.0
        if key == "box_cross_pct":
            box = float(line.counts.get("passes_into_box", 0.0))
            return 100.0 * float(line.counts.get("crosses_into_box", 0.0)) / box if box else 0.0
        if key == "shot_touch_pct":
            touches = float(line.counts.get("touches", 0.0))
            return 100.0 * float(line.counts.get("shots", 0.0)) / touches if touches else 0.0
        if key == "xg_per_shot":
            shots = float(line.counts.get("shots", 0.0))
            return float(line.counts.get("npxg", 0.0)) / shots if shots else 0.0
        count_key = {
            "desafios_entradas": "desafios_entradas",
            "faltas": "faltas",
            "tackles": "tackles",
            "interceptions": "interceptions",
            "aerial_wins": "aerial_wins",
            "long_balls_duel": "long_balls_duel",
            "long_balls_free": "long_balls_free",
            "deep_progressions": "deep_progressions",
            "dribbles": "dribbles",
            "turnovers": "turnovers",
            "xg_assisted": "xg_assisted",
            "op_xg_assisted": "op_xg_assisted",
            "fouls_won": "fouls_won",
            "recuperos_post_duelo": "recuperos_post_duelo",
            "npxg": "npxg",
            "shots": "shots",
            "touches_box": "touches_box",
            "assists": "assists",
            "key_passes": "key_passes",
            "through_balls": "through_balls",
            "offsides": "offsides",
            "goals": "goals",
            "receptions_box": "receptions_box",
            "ground_duels": "ground_duels",
        }.get(key, key)
        raw = float(line.counts.get(count_key, 0.0))
        if unit == "per90":
            return (raw / share) * 90.0 / minutes
        return raw

    def _axes_for(
        self, target: _Line, cohort: list[_Line], group: str
    ) -> list[RadarAxisDict]:
        from scipy import stats

        profile = PROFILES[group]
        axes: list[RadarAxisDict] = []
        for key, label, unit, inverted in profile:
            if key == "passing_pct":
                value = self._display_value(target, "passing_pct", unit)
                peers = [self._display_value(line, "passing_pct", unit) for line in cohort]
            else:
                value = self._display_value(target, key, unit)
                peers = [self._display_value(line, key, unit) for line in cohort]
            mean = float(sum(peers) / len(peers)) if peers else 0.0
            lo = float(min(peers)) if peers else 0.0
            hi = float(max(peers)) if peers else 0.0
            pct = int(stats.percentileofscore(peers, value, kind="rank")) if peers else 0
            if inverted:
                pct = 100 - pct
            pct = int(max(0, min(100, pct)))
            axes.append(
                RadarAxisDict(
                    key=key,
                    label=label,
                    value=round(float(value), 2),
                    unit=unit,
                    percentile=pct,
                    inverted=inverted,
                    cohort_mean=round(mean, 2),
                    cohort_min=round(lo, 2),
                    cohort_max=round(hi, 2),
                    peers=[round(float(item), 2) for item in peers],
                )
            )
        return axes
