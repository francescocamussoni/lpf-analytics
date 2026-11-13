"""Move legacy date-layout matches into the year and matchday tree."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lpf.core.paths import canonical_events_path, catalog_path, is_year_layout
from lpf.scraping.domain.stage import StageClassificationError, placement_from_match_info
from lpf.scraping.normalize.events import build_delivery_document

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class MigrateReport:
    moved: int
    skipped_existing: int
    failed: list[tuple[str, str]]


def migrate_data_root(data_root: Path) -> MigrateReport:
    moved = 0
    skipped_existing = 0
    failed: list[tuple[str, str]] = []
    conn, tables = _open_catalog(data_root)
    try:
        for events_file in _legacy_event_files(data_root):
            outcome = _migrate_one(data_root, events_file, conn, tables, failed)
            if outcome == "moved":
                moved += 1
            elif outcome == "skipped":
                skipped_existing += 1
    finally:
        squads = data_root / "raw" / "squads"
        if squads.exists():
            shutil.rmtree(squads)
        if conn is not None:
            conn.close()
    return MigrateReport(
        moved=moved,
        skipped_existing=skipped_existing,
        failed=failed,
    )


def _legacy_event_files(data_root: Path) -> list[Path]:
    events_root = data_root / "events"
    if not events_root.is_dir():
        return []
    found: list[Path] = []
    season_dirs = sorted(
        path
        for path in events_root.glob("liga-profesional-argentina-*")
        if path.is_dir()
    )
    for season_dir in season_dirs:
        for path in sorted(season_dir.rglob("*.events.json")):
            parts = path.relative_to(season_dir).parts
            if len(parts) != 4 or not _DATE.match(parts[2]):
                continue
            found.append(path)
    return found


def _migrate_one(
    data_root: Path,
    events_file: Path,
    conn: sqlite3.Connection | None,
    tables: set[str],
    failed: list[tuple[str, str]],
) -> str | None:
    rel = events_file.relative_to(data_root / "events")
    season, team, rival, kickoff, filename = rel.parts
    match_id = filename.removesuffix(".events.json")
    raw_file = (data_root / "raw" / rel).with_name(f"{match_id}.matchevent.json")
    if not raw_file.is_file():
        failed.append((match_id, "matchevent ausente"))
        return None

    try:
        payload = json.loads(raw_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        failed.append((match_id, str(exc)))
        return None
    if not isinstance(payload, dict):
        failed.append((match_id, "matchevent inválido"))
        return None

    match_info = payload.get("matchInfo")
    if not isinstance(match_info, dict):
        match_info = {}

    placement_error: StageClassificationError | None = None
    try:
        placement = placement_from_match_info(match_info)
    except StageClassificationError as exc:
        placement = None
        placement_error = exc

    dest: Path | None = None
    if placement is not None:
        dest = canonical_events_path(
            data_root,
            placement.anio,
            placement.torneo,
            team,
            rival,
            placement.jornada,
            match_id,
        )
        if _is_complete(dest):
            _point_catalog(conn, tables, data_root, match_id, team, rival, dest)
            _delete_pair(events_file, raw_file)
            return "skipped"

    if placement is None:
        # The sibling feed cannot be classified. A complete file already in
        # the year tree is still the destination: drop the old pair, do not
        # rewrite it.
        existing = _existing_complete(data_root, team, rival, match_id)
        if existing is None:
            stage_name = (
                placement_error.stage_name
                if placement_error
                else "stage no clasificado"
            )
            failed.append((match_id, stage_name))
            return None
        _point_catalog(conn, tables, data_root, match_id, team, rival, existing)
        _delete_pair(events_file, raw_file)
        return "skipped"

    assert dest is not None
    stage = match_info.get("stage") or {}
    stage_name = str(stage.get("name") or "") if isinstance(stage, dict) else ""
    week_raw = match_info.get("week")
    week = None if week_raw is None else str(week_raw)
    try:
        delivery = build_delivery_document(
            payload,
            match_url=_match_url(events_file),
            season_slug=season,
            kickoff_date=kickoff,
            source_match_id=match_id,
            placement=placement,
            stage_name=stage_name,
            week=week,
        )
        delivery["storage_perspective"] = {
            "team_slug": team,
            "rival_slug": rival,
        }
        _write_json(dest, delivery)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        failed.append((match_id, str(exc)))
        return None

    _point_catalog(conn, tables, data_root, match_id, team, rival, dest)
    _delete_pair(events_file, raw_file)
    return "moved"


def _is_complete(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(body, dict) and body.get("coverage") == "complete"


def _existing_complete(data_root: Path, team: str, rival: str, match_id: str) -> Path | None:
    events_root = data_root / "events"
    if not events_root.is_dir():
        return None
    pattern = f"[0-9][0-9][0-9][0-9]/*/{team}/{rival}/*/{match_id}.events.json"
    found: list[Path] = []
    for path in events_root.glob(pattern):
        if not is_year_layout(path.relative_to(events_root).parts):
            continue
        if _is_complete(path):
            found.append(path)
    if not found:
        return None
    return sorted(found)[0]


def _delete_pair(events_file: Path, raw_file: Path) -> None:
    events_file.unlink(missing_ok=True)
    raw_file.unlink(missing_ok=True)


def _match_url(events_file: Path) -> str:
    try:
        doc = json.loads(events_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(doc, dict):
        return ""
    provenance = doc.get("provenance")
    if isinstance(provenance, dict) and provenance.get("match_url"):
        return str(provenance["match_url"])
    return ""


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _open_catalog(data_root: Path) -> tuple[sqlite3.Connection | None, set[str]]:
    path = catalog_path(data_root)
    if not path.is_file():
        return None, set()
    conn = sqlite3.connect(path)
    present = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    if "matches" not in present and "match_perspectives" not in present:
        conn.close()
        return None, set()
    return conn, present


def _point_catalog(
    conn: sqlite3.Connection | None,
    tables: set[str],
    data_root: Path,
    match_id: str,
    team: str,
    rival: str,
    dest: Path,
) -> None:
    if conn is None:
        return
    rel = dest.relative_to(data_root).as_posix()
    if "matches" in tables:
        conn.execute(
            "UPDATE matches SET events_path = ?, raw_path = NULL WHERE source_match_id = ?",
            (rel, match_id),
        )
    if "match_perspectives" in tables:
        conn.execute(
            """
            UPDATE match_perspectives
            SET events_path = ?, raw_path = NULL
            WHERE source_match_id = ? AND team_slug = ? AND rival_slug = ?
            """,
            (rel, match_id, team, rival),
        )
    conn.commit()
