"""Persist per-season squad JSONP for ``PlayerRegistry``."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

from lpf.core.paths import players_file
from lpf.scraping.discover.browser import parse_jsonp

PersistStatus = Literal["written", "failed"]


def _require_squads(payload: dict[str, Any]) -> dict[str, Any]:
    squad = payload.get("squad")
    if not isinstance(squad, list) or not squad:
        raise ValueError("squad payload is missing or empty")
    return payload


def parse_squads_payload(raw: str | bytes | dict[str, Any]) -> dict[str, Any]:
    """Parse a ``soccerdata/squads`` body (plain JSON or JSONP).

    Raises
    ------
    ValueError
        If the body is illegible or ``squad`` is missing/empty.
    """
    if isinstance(raw, dict):
        return _require_squads(raw)
    text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw).strip()
    obj: Any
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        try:
            obj = parse_jsonp(text)
        except (ValueError, json.JSONDecodeError, TypeError) as exc:
            raise ValueError("illegible squads payload") from exc
    if not isinstance(obj, dict):
        raise ValueError("squad payload is missing or empty")  # noqa: TRY004
    return _require_squads(obj)


def wrap_squads_jsonp(payload: dict[str, Any]) -> str:
    """Wrap a squads object in the ``W{hex}(…)`` envelope ``PlayerRegistry`` reads."""
    inner = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(inner.encode("utf-8")).hexdigest()
    return f"W{digest}({inner})"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def persist_squads_year(
    data_root: Path,
    year: int,
    payload: dict[str, Any] | None,
) -> PersistStatus:
    """Write ``players_{year}.json`` and a raw snapshot, or leave disk unchanged."""
    if payload is None:
        return "failed"
    try:
        validated = _require_squads(payload)
    except ValueError:
        return "failed"

    delivery = players_file(data_root, year)
    raw_path = data_root / "raw" / "squads" / f"players_{year}.json"
    _atomic_write_text(delivery, wrap_squads_jsonp(validated))
    _atomic_write_text(
        raw_path,
        json.dumps(validated, ensure_ascii=False, indent=2),
    )
    return "written"


def squad_counts(payload: dict[str, Any]) -> tuple[int, int]:
    """Return ``(squad_count, person_count)``."""
    squads = payload.get("squad") or []
    people = 0
    for squad in squads:
        if isinstance(squad, dict):
            people += len(squad.get("person") or [])
    return len(squads), people


def is_player_person(person: dict[str, Any]) -> bool:
    """Return True when the row is a player (missing ``type`` counts as player)."""
    kind = person.get("type")
    if kind is None or kind == "":
        return True
    return str(kind).lower() == "player"


def _parse_iso_date(raw: str) -> date | None:
    text = raw.strip().rstrip("Z")
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def is_valid_date_of_birth(raw: object, *, calendar_start: date | None = None) -> bool:
    """Return True for a parseable ISO date not after *calendar_start* when given."""
    if raw is None:
        return False
    parsed = _parse_iso_date(str(raw))
    if parsed is None:
        return False
    return calendar_start is None or parsed <= calendar_start


def calendar_start_from_squad(squad: dict[str, Any]) -> date | None:
    raw = squad.get("tournamentCalendarStartDate")
    if raw is None or raw == "":
        return None
    return _parse_iso_date(str(raw))


def count_date_of_birth_fields(payload: dict[str, Any]) -> int:
    """Count person rows with a non-empty ``dateOfBirth`` string."""
    total = 0
    for squad in payload.get("squad") or []:
        if not isinstance(squad, dict):
            continue
        for person in squad.get("person") or []:
            if isinstance(person, dict) and str(person.get("dateOfBirth") or "").strip():
                total += 1
    return total


def person_count_in_payload(payload: dict[str, Any]) -> int:
    total = 0
    for squad in payload.get("squad") or []:
        if isinstance(squad, dict):
            total += len(squad.get("person") or [])
    return total


def choose_richest_squads(payloads: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the club ``squads`` body with the most ``dateOfBirth`` values.

    Tie-break: more ``person`` rows, then the last payload in *payloads*.
    """
    if not payloads:
        return None
    best = payloads[0]
    best_key = (count_date_of_birth_fields(best), person_count_in_payload(best), 0)
    for index, payload in enumerate(payloads[1:], start=1):
        key = (count_date_of_birth_fields(payload), person_count_in_payload(payload), index)
        if key >= best_key:
            best = payload
            best_key = key
    return best


def extract_birthday_index(payload: dict[str, Any]) -> dict[str, str]:
    """Map ``person.id`` → source ``dateOfBirth``. First valid date wins."""
    index: dict[str, str] = {}
    for squad in payload.get("squad") or []:
        if not isinstance(squad, dict):
            continue
        start = calendar_start_from_squad(squad)
        for person in squad.get("person") or []:
            if not isinstance(person, dict):
                continue
            person_id = str(person.get("id") or "").strip()
            if not person_id or person_id in index:
                continue
            raw = person.get("dateOfBirth")
            if not is_valid_date_of_birth(raw, calendar_start=start):
                continue
            index[person_id] = str(raw).strip()[:10]
    return index


def apply_birthdays(
    payload: dict[str, Any],
    dates: dict[str, str],
) -> dict[str, Any]:
    """Return a copy of *payload* with ``dateOfBirth`` set on matching ids.

    Does not add persons, does not write ``age``, does not invent dates.
    """
    enriched = copy.deepcopy(payload)
    for squad in enriched.get("squad") or []:
        if not isinstance(squad, dict):
            continue
        people = squad.get("person")
        if not isinstance(people, list):
            continue
        for person in people:
            if not isinstance(person, dict):
                continue
            person_id = str(person.get("id") or "").strip()
            if person_id not in dates:
                continue
            person["dateOfBirth"] = dates[person_id]
            person.pop("age", None)
    return enriched


@dataclass(frozen=True)
class CoverageCounts:
    """Unique player ids in a plantel payload after enrichment."""

    player_ids: int
    with_dob: int
    without_dob: int


def coverage_counts(payload: dict[str, Any]) -> CoverageCounts:
    """Count distinct player ids with vs without ``dateOfBirth``."""
    with_dob: set[str] = set()
    without_dob: set[str] = set()
    for squad in payload.get("squad") or []:
        if not isinstance(squad, dict):
            continue
        for person in squad.get("person") or []:
            if not isinstance(person, dict) or not is_player_person(person):
                continue
            person_id = str(person.get("id") or "").strip()
            if not person_id:
                continue
            if str(person.get("dateOfBirth") or "").strip():
                with_dob.add(person_id)
            else:
                without_dob.add(person_id)
    without_dob -= with_dob
    return CoverageCounts(
        player_ids=len(with_dob | without_dob),
        with_dob=len(with_dob),
        without_dob=len(without_dob),
    )


def load_players_year(data_root: Path, year: int) -> dict[str, Any] | None:
    """Read ``players_{year}.json`` if present and parseable."""
    path = players_file(data_root, year)
    if not path.is_file():
        return None
    try:
        return parse_squads_payload(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def persist_club_squad_raw(
    data_root: Path,
    year: int,
    contestant_id: str,
    payload: dict[str, Any],
) -> Path:
    """Write the chosen club ``squads`` body under ``raw/squads/club/``."""
    path = (
        data_root
        / "raw"
        / "squads"
        / "club"
        / str(year)
        / f"{contestant_id}.json"
    )
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2))
    return path


def persist_birthdays_year(
    data_root: Path,
    year: int,
    payload: dict[str, Any],
    dates: dict[str, str],
) -> PersistStatus:
    """Enrich the existing plantel JSONP with ``dateOfBirth``, or leave disk.

    Writes only when *dates* is non-empty. Does not touch
    ``raw/squads/players_{year}.json``.
    """
    if not dates:
        return "failed"
    delivery = players_file(data_root, year)
    if not delivery.is_file():
        return "failed"
    enriched = apply_birthdays(payload, dates)
    counts = coverage_counts(enriched)
    if counts.with_dob < 1:
        return "failed"
    _atomic_write_text(delivery, wrap_squads_jsonp(enriched))
    return "written"
