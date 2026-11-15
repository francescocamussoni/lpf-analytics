"""Player name resolution from per-season JSONP squad files."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import ClassVar

from lpf.analytics.config import get_data_root_path
from lpf.core.paths import resolve_players_file

_JSONP_PATTERN = re.compile(r"^W[0-9a-f]+\((.+)\)$", re.DOTALL)
logger = logging.getLogger(__name__)


def parse_squad_jsonp(raw_text: str) -> dict:
    """Unwrap the JSONP envelope used by the per-season squad files."""
    match = _JSONP_PATTERN.match(raw_text.strip())
    if not match:
        raise ValueError("Unexpected players file format — JSONP wrapper not found")
    return json.loads(match.group(1))


def parse_date_of_birth(raw: object) -> date | None:
    """Parse an ISO ``dateOfBirth``. Invalid or empty values become ``None``."""
    if raw is None:
        return None
    text = str(raw).strip().rstrip("Z")
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def squad_path(year: int) -> Path:
    """Return the expected path of the squad file for a season year."""
    return resolve_players_file(get_data_root_path(), year)


@dataclass(frozen=True)
class PlayerInfo:
    """Resolved player metadata."""

    match_name: str
    last_name: str
    position: str | None
    shirt_number: int | None
    team_id: str
    date_of_birth: date | None = None


class PlayerRegistry:
    """Singleton registry mapping player IDs to display names."""

    _instance: ClassVar[PlayerRegistry | None] = None
    _cache: dict[int, dict[str, PlayerInfo]]

    def __init__(self) -> None:
        self._cache = {}

    @classmethod
    def get_instance(cls) -> PlayerRegistry:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def load(self, year: int) -> None:
        """Load ``players_{year}.json`` from the configured data root."""
        if year in self._cache:
            return

        players_path = squad_path(year)
        if not players_path.is_file():
            raise FileNotFoundError(f"Players file not found: {players_path}")

        payload = parse_squad_jsonp(players_path.read_text(encoding="utf-8"))
        lookup: dict[str, PlayerInfo] = {}

        for squad in payload.get("squad", []):
            team_id = str(squad.get("contestantId", ""))
            for person in squad.get("person", []):
                player_id = str(person["id"])
                lookup[player_id] = PlayerInfo(
                    match_name=str(person.get("matchName", person.get("lastName", player_id))),
                    last_name=str(person.get("lastName", player_id)),
                    position=person.get("position"),
                    shirt_number=person.get("shirtNumber"),
                    team_id=team_id,
                    date_of_birth=parse_date_of_birth(person.get("dateOfBirth")),
                )

        self._cache[year] = lookup

    def get_name(self, player_id: str, year: int | None = None) -> str:
        """
        Resolve a player ID to a display name.

        Falls back to ``lastName``, then the raw ID with a warning.
        """
        if year is not None:
            self.load(year)

        for registry in self._cache.values():
            if player_id in registry:
                info = registry[player_id]
                return info.match_name or info.last_name

        if year is None and self._cache:
            for registry in self._cache.values():
                if player_id in registry:
                    info = registry[player_id]
                    return info.match_name or info.last_name

        logger.warning("Could not resolve player_id=%s in PlayerRegistry", player_id)
        return player_id

    def birth_date(self, player_id: str) -> date | None:
        """Return the first loaded ``dateOfBirth`` for ``player_id``, if any."""
        for year in sorted(self._cache):
            info = self._cache[year].get(player_id)
            if info is not None and info.date_of_birth is not None:
                return info.date_of_birth
        return None

    def get_info(self, player_id: str, year: int) -> PlayerInfo | None:
        """Return full player info for a given year, if loaded."""
        self.load(year)
        return self._cache.get(year, {}).get(player_id)

    def resolve_jugador(
        self,
        jugador: str,
        events: list,
        *,
        years: set[int] | None = None,
    ) -> tuple[str, str]:
        """
        Resolve a player selector to ``(player_id, display_name)``.

        ``jugador`` may be an Opta ``player_id`` present in ``events``, or a
        case-insensitive match against ``matchName`` / ``lastName`` in the
        player registry for the supplied ``years``.
        """
        from lpf.analytics.models.canonical_event import CanonicalEvent

        player_ids_in_scope = {
            event.player_id
            for event in events
            if isinstance(event, CanonicalEvent) and event.player_id
        }
        if not player_ids_in_scope:
            raise ValueError(
                f"Jugador '{jugador}' not found in selected scope — no player events loaded"
            )

        if jugador in player_ids_in_scope:
            display = self.get_name(jugador, year=max(years) if years else None)
            return jugador, display

        if years:
            for year in sorted(years):
                self.load(year)

        query = jugador.strip().lower()
        matches: list[tuple[str, str]] = []
        seen_ids: set[str] = set()

        for registry in self._cache.values():
            for player_id, info in registry.items():
                if player_id not in player_ids_in_scope or player_id in seen_ids:
                    continue
                if self._name_matches(query, info):
                    seen_ids.add(player_id)
                    matches.append((player_id, info.match_name or info.last_name))

        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            options = ", ".join(f"{name} ({pid})" for pid, name in matches)
            raise ValueError(
                f"Ambiguous jugador '{jugador}' in selected scope. Matches: {options}"
            )

        raise ValueError(
            f"Jugador '{jugador}' not found in selected scope. "
            "Use an Opta player_id or a matchName from players_{{year}}.json"
        )

    @staticmethod
    def _name_matches(query: str, info: PlayerInfo) -> bool:
        for candidate in (info.match_name, info.last_name):
            if not candidate:
                continue
            normalized = candidate.strip().lower()
            if query == normalized or query in normalized:
                return True
        return False

    @staticmethod
    def _parse_jsonp(raw_text: str) -> dict:
        return parse_squad_jsonp(raw_text)
