"""Final-third entries credited with the chain's shot xG.

An entry is the first successful pass or carry in an open-play chain that
starts on or behind the final-third line and ends beyond it. The end point
picks the cell on a 5 by 2 grid: five channels across the width, and a
split on the drawn penalty-area line. One entry per chain, so a later
return into the third does not count the same shot twice.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from lpf.analytics.analysis.action_xt_chains import (
    PossessionChain,
    ValuedAction,
    _chain_matches_club,
    _resolve_chain_scope,
)
from lpf.analytics.models.pitch import (
    DRAWN_BOX_DEPTH,
    FINAL_THIRD_X,
    PITCH_LENGTH,
    PITCH_WIDTH,
)
from lpf.analytics.models.xt import format_published
from lpf.analytics.types import (
    FinalThirdEntriesResultDict,
    FinalThirdEntryDict,
    FinalThirdZoneDict,
)

Lado = Literal["favor", "contra"]
N_BANDS = 5
# The deep half starts on the penalty-area line the pitch draws, not the
# arithmetic midpoint of the final third. Both halves run the full width.
DEEP_X = PITCH_LENGTH - DRAWN_BOX_DEPTH
ZONE_IDS: tuple[str, ...] = tuple(
    f"{section}-{index}" for section in ("near", "deep") for index in range(N_BANDS)
)
_BAND_HEIGHT = PITCH_WIDTH / N_BANDS


@dataclass(frozen=True)
class FinalThirdEntry:
    """One chain's first arrival beyond the final-third line."""

    x0: float
    y0: float
    x1: float
    y1: float
    zone_id: str
    shot_xg: float
    goal: bool


def _band_index(y: float) -> int:
    y_clamped = min(max(y, 0.0), PITCH_WIDTH)
    if y_clamped >= PITCH_WIDTH:
        return N_BANDS - 1
    return min(N_BANDS - 1, int(y_clamped / _BAND_HEIGHT))


def zone_id_for(x: float, y: float) -> str:
    """Cell for an arrival at ``(x, y)`` in the attacking frame.

    Canonical ``y`` has its origin on the top touchline, so band 0 is the
    top channel. ``x`` on or past the drawn penalty-area line is the deep half,
    including the channels wide of the box.
    """
    section = "deep" if x >= DEEP_X else "near"
    return f"{section}-{_band_index(y)}"


def zone_bounds(zone_id: str) -> tuple[float, float, float, float]:
    """Canonical rectangle ``(x0, y0, x1, y1)`` with ``y`` growing downward."""
    section, _, index_text = zone_id.partition("-")
    if section not in {"near", "deep"}:
        raise ValueError(f"unknown zone {zone_id!r}")
    index = int(index_text)
    if index < 0 or index >= N_BANDS:
        raise ValueError(f"unknown zone {zone_id!r}")
    x0 = FINAL_THIRD_X if section == "near" else DEEP_X
    x1 = DEEP_X if section == "near" else PITCH_LENGTH
    y0 = index * _BAND_HEIGHT
    y1 = PITCH_WIDTH if index == N_BANDS - 1 else (index + 1) * _BAND_HEIGHT
    return (x0, y0, x1, y1)


def _crosses(action: ValuedAction) -> bool:
    if action.kind == "pass":
        if action.outcome != "success":
            return False
    elif action.kind != "carry":
        return False
    return action.x0 <= FINAL_THIRD_X < action.x1


def first_entry(chain: PossessionChain) -> FinalThirdEntry | None:
    """Return the chain's first final-third entry, or ``None``."""
    for action in chain.actions:
        if not _crosses(action):
            continue
        shot_xg = float(chain.shot_xg) if chain.shot_end else 0.0
        return FinalThirdEntry(
            x0=action.x0,
            y0=action.y0,
            x1=action.x1,
            y1=action.y1,
            zone_id=zone_id_for(action.x1, action.y1),
            shot_xg=shot_xg,
            goal=bool(chain.goal_end),
        )
    return None


def _owns(chain: PossessionChain, equipo: str, resolved_team_id: str | None) -> bool:
    return _chain_matches_club(chain, equipo, resolved_team_id=resolved_team_id)


def entries_for_side(
    chains: list[PossessionChain],
    *,
    equipo: str,
    lado: Lado,
    resolved_team_id: str | None = None,
) -> list[FinalThirdEntry]:
    """Keep one side's chains and take each chain's first entry."""
    selected: list[FinalThirdEntry] = []
    for chain in chains:
        owns = _owns(chain, equipo, resolved_team_id)
        if lado == "favor" and not owns:
            continue
        if lado == "contra" and owns:
            continue
        entry = first_entry(chain)
        if entry is not None:
            selected.append(entry)
    return selected


def _zone_rows(entries: list[FinalThirdEntry]) -> list[FinalThirdZoneDict]:
    rows: list[FinalThirdZoneDict] = []
    for zone_id in ZONE_IDS:
        credited = [entry for entry in entries if entry.zone_id == zone_id]
        xg_sum = float(sum(entry.shot_xg for entry in credited))
        rows.append(
            {
                "zone_id": zone_id,
                "count": len(credited),
                "xg_sum": xg_sum,
                "xg_published": format_published(xg_sum),
                "goals": sum(1 for entry in credited if entry.goal),
            }
        )
    return rows


def _entry_row(entry: FinalThirdEntry) -> FinalThirdEntryDict:
    return {
        "x0": entry.x0,
        "y0": entry.y0,
        "x1": entry.x1,
        "y1": entry.y1,
        "zone_id": entry.zone_id,
        "shot_xg": entry.shot_xg,
        "goal": entry.goal,
    }


def pack_entries(
    entries: list[FinalThirdEntry],
    *,
    scope: str,
    lado: Lado,
    equipo: str,
    anio: int,
    torneo: str,
    n_matches: int,
    rival: str | None = None,
    fecha: str | None = None,
) -> FinalThirdEntriesResultDict:
    """Build the public table. Empty zones stay present with a zero count."""
    zones = _zone_rows(entries)
    xg_sum = float(sum(entry.shot_xg for entry in entries))
    return {
        "scope": scope,
        "lado": lado,
        "equipo": equipo,
        "rival": rival,
        "fecha": fecha,
        "anio": anio,
        "torneo": torneo,
        "n_matches": n_matches,
        "n_entries": len(entries),
        "xg_sum": xg_sum,
        "xg_published": format_published(xg_sum),
        "n_goals": sum(1 for entry in entries if entry.goal),
        "zones": zones,
        "entries": [_entry_row(entry) for entry in entries],
    }


def _require_lado(lado: str) -> Lado:
    if lado not in {"favor", "contra"}:
        raise ValueError("lado must be 'favor' or 'contra'")
    return lado  # type: ignore[return-value]


def analyze_final_third_entries(
    *,
    anio: int,
    torneo: str,
    equipo: str,
    lado: Lado,
    rival: str | None = None,
    fecha: str | None = None,
) -> FinalThirdEntriesResultDict:
    """Credit open-play final-third entries for or against ``equipo``.

    Does not refit and does not write a file. Shot xG comes from the packaged
    model already attached to each chain.
    """
    if not equipo:
        raise ValueError("final third entries require equipo")
    checked = _require_lado(lado)
    scope = _resolve_chain_scope(
        anio=anio, torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )

    from lpf.analytics.analysis.action_xt_chains import _resolve_club_id, isolate_chains
    from lpf.analytics.analysis.xt_surface import _canonical_xg
    from lpf.analytics.data.loader import DataLoader
    from lpf.core.coverage import Coverage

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

    strategy = _canonical_xg()
    entries: list[FinalThirdEntry] = []
    for meta in unique:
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
        club_id = _resolve_club_id(loader, meta, equipo)
        entries.extend(
            entries_for_side(
                chains,
                equipo=equipo,
                lado=checked,
                resolved_team_id=club_id,
            )
        )
    match_fecha = unique[0].jornada if scope == "match" and unique else None
    return pack_entries(
        entries,
        scope=scope,
        lado=checked,
        equipo=equipo,
        anio=anio,
        torneo=torneo,
        n_matches=len(unique),
        rival=rival if scope == "match" else None,
        fecha=match_fecha,
    )
