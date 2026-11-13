"""Classify a Scoresway matchInfo into year, tournament folder, and jornada."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_TORNEO = {
    "1st Phase": "apertura",
    "2nd Phase": "clausura",
    "Apertura": "apertura",
    "Clausura": "clausura",
}
_RONDAS = {
    "8th Finals": "octavos",
    "Quarter-finals": "cuartos",
    "Semi-finals": "semifinal",
    "Final": "final",
}


class StageClassificationError(ValueError):
    def __init__(self, stage_name: str) -> None:
        self.stage_name = stage_name
        super().__init__(f"stage no clasificado: {stage_name}")


@dataclass(frozen=True)
class MatchPlacement:
    anio: str
    torneo: str
    jornada: str


def placement_from_match_info(match_info: dict[str, Any]) -> MatchPlacement:
    calendar = match_info.get("tournamentCalendar") or {}
    anio = str(calendar.get("name") or "")
    if len(anio) != 4 or not anio.isdigit():
        raise StageClassificationError(anio or "<sin año>")
    stage = match_info.get("stage") or {}
    stage_name = str(stage.get("name") or "")
    if " - " in stage_name:
        prefix, suffix = stage_name.split(" - ", 1)
    else:
        prefix, suffix = stage_name, None
    torneo = _TORNEO.get(prefix)
    if torneo is None:
        raise StageClassificationError(stage_name)
    if suffix is None:
        week = match_info.get("week")
        week_text = str(week) if week is not None else ""
        if not week_text.isdigit():
            raise StageClassificationError(stage_name)
        return MatchPlacement(anio, torneo, f"fecha-{int(week_text):02d}")
    jornada = _RONDAS.get(suffix)
    if jornada is None:
        raise StageClassificationError(stage_name)
    return MatchPlacement(anio, torneo, jornada)
