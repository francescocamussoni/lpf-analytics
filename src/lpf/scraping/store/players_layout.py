"""Persist per-season squad JSONP for ``PlayerRegistry``."""

from __future__ import annotations

import hashlib
import json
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
        raise ValueError("squad payload is missing or empty")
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
