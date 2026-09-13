"""Write event and raw JSON under temporada/team/rival/fecha layout."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from lpf.scraping.catalog.db import settings_relative
from lpf.scraping.settings import Settings


class CompleteFileExistsError(FileExistsError):
    """Raised when attempting to overwrite an existing complete delivery."""


_DATE_SEGMENT = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_date_segment(segment: str) -> bool:
    return bool(_DATE_SEGMENT.match(segment))


def match_artifact_paths(
    settings: Settings,
    season_slug: str,
    team_slug: str,
    rival_slug: str,
    kickoff_date: str,
    source_match_id: str,
) -> tuple[Path, Path]:
    """Canonical layout: events|raw/{season}/{team}/{rival}/{fecha}/{id}.*"""
    base_events = (
        settings.events_dir / season_slug / team_slug / rival_slug / kickoff_date
    )
    base_raw = settings.raw_dir / season_slug / team_slug / rival_slug / kickoff_date
    events_path = base_events / f"{source_match_id}.events.json"
    raw_path = base_raw / f"{source_match_id}.matchevent.json"
    return events_path, raw_path


def legacy_date_artifact_paths(
    settings: Settings,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
) -> tuple[Path, Path]:
    """Legacy layout used until capture migrates to perspectives (001)."""
    base_events = settings.events_dir / season_slug / kickoff_date
    base_raw = settings.raw_dir / season_slug / kickoff_date
    events_path = base_events / f"{source_match_id}.events.json"
    raw_path = base_raw / f"{source_match_id}.matchevent.json"
    return events_path, raw_path


def relative_artifact_paths(
    settings: Settings,
    season_slug: str,
    team_slug: str,
    rival_slug: str,
    kickoff_date: str,
    source_match_id: str,
) -> tuple[str, str]:
    events_path, raw_path = match_artifact_paths(
        settings,
        season_slug,
        team_slug,
        rival_slug,
        kickoff_date,
        source_match_id,
    )
    return (
        settings_relative(settings, events_path).as_posix(),
        settings_relative(settings, raw_path).as_posix(),
    )


def legacy_date_relative_artifact_paths(
    settings: Settings,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
) -> tuple[str, str]:
    events_path, raw_path = legacy_date_artifact_paths(
        settings, season_slug, kickoff_date, source_match_id
    )
    return (
        settings_relative(settings, events_path).as_posix(),
        settings_relative(settings, raw_path).as_posix(),
    )


def _write_json(path: Path, payload: dict[str, Any] | list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_match_artifacts(
    settings: Settings,
    *,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
    raw_payload: dict[str, Any],
    delivery_document: dict[str, Any],
    allow_overwrite: bool = False,
) -> tuple[Path, Path]:
    """Persist raw matchevent and normalized events JSON (legacy date layout)."""
    events_path, raw_path = legacy_date_artifact_paths(
        settings, season_slug, kickoff_date, source_match_id
    )
    if (
        not allow_overwrite
        and delivery_document.get("coverage") == "complete"
        and events_path.is_file()
        and raw_path.is_file()
    ):
        raise CompleteFileExistsError(
            f"Ya existe entrega complete para {source_match_id} en {events_path.parent}"
        )

    _write_json(raw_path, raw_payload)
    _write_json(events_path, delivery_document)
    return events_path, raw_path


def write_perspective_artifacts(
    settings: Settings,
    *,
    season_slug: str,
    team_slug: str,
    rival_slug: str,
    kickoff_date: str,
    source_match_id: str,
    raw_payload: dict[str, Any],
    delivery_document: dict[str, Any],
    allow_overwrite: bool = False,
) -> tuple[Path, Path]:
    """Persist artifacts under team/rival/fecha perspective paths."""
    events_path, raw_path = match_artifact_paths(
        settings,
        season_slug,
        team_slug,
        rival_slug,
        kickoff_date,
        source_match_id,
    )
    if (
        not allow_overwrite
        and delivery_document.get("coverage") == "complete"
        and events_path.is_file()
        and raw_path.is_file()
    ):
        raise CompleteFileExistsError(
            f"Ya existe entrega complete para {source_match_id} "
            f"en {team_slug}/{rival_slug}/{kickoff_date}"
        )

    _write_json(raw_path, raw_payload)
    _write_json(events_path, delivery_document)
    return events_path, raw_path


def both_artifacts_exist(
    settings: Settings,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
) -> bool:
    events_path, raw_path = legacy_date_artifact_paths(
        settings, season_slug, kickoff_date, source_match_id
    )
    return events_path.is_file() and raw_path.is_file()


def perspective_artifacts_exist(
    settings: Settings,
    season_slug: str,
    team_slug: str,
    rival_slug: str,
    kickoff_date: str,
    source_match_id: str,
) -> bool:
    events_path, raw_path = match_artifact_paths(
        settings,
        season_slug,
        team_slug,
        rival_slug,
        kickoff_date,
        source_match_id,
    )
    return events_path.is_file() and raw_path.is_file()


def is_legacy_date_layout(relative_parts: tuple[str, ...]) -> bool:
    """True when path is `{season}/{YYYY-MM-DD}/{file}` (legacy 001 layout)."""
    return len(relative_parts) == 3 and _is_date_segment(relative_parts[1])


def is_perspective_layout_without_date(relative_parts: tuple[str, ...]) -> bool:
    """True when path is `{season}/{team}/{rival}/{file}` (transitional 002)."""
    return len(relative_parts) == 4 and not _is_date_segment(relative_parts[1])


def is_perspective_layout(relative_parts: tuple[str, ...]) -> bool:
    """True when path is `{season}/{team}/{rival}/{YYYY-MM-DD}/{file}`."""
    return (
        len(relative_parts) == 5
        and not _is_date_segment(relative_parts[1])
        and _is_date_segment(relative_parts[3])
    )


def copy_perspective_artifacts(
    settings: Settings,
    *,
    season_slug: str,
    kickoff_date: str,
    source_match_id: str,
    from_team: str,
    from_rival: str,
    to_team: str,
    to_rival: str,
    allow_overwrite: bool = False,
) -> tuple[Path, Path]:
    """
    Copy events+raw from one perspective to its mirror path.

    Raw file is byte-identical; events delivery updates ``provenance.raw_relpath``
    and ``storage_perspective`` for the target path.
    """
    src_events, src_raw = match_artifact_paths(
        settings,
        season_slug,
        from_team,
        from_rival,
        kickoff_date,
        source_match_id,
    )
    dst_events, dst_raw = match_artifact_paths(
        settings,
        season_slug,
        to_team,
        to_rival,
        kickoff_date,
        source_match_id,
    )
    if not src_events.is_file() or not src_raw.is_file():
        raise FileNotFoundError(
            f"Faltan artefactos fuente en {from_team}/{from_rival}/{kickoff_date} "
            f"para {source_match_id}"
        )
    if (
        not allow_overwrite
        and dst_events.is_file()
        and dst_raw.is_file()
    ):
        raise CompleteFileExistsError(
            f"Ya existe entrega complete para {source_match_id} "
            f"en {to_team}/{to_rival}/{kickoff_date}"
        )

    dst_raw.parent.mkdir(parents=True, exist_ok=True)
    dst_events.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_raw, dst_raw)

    delivery = json.loads(src_events.read_text(encoding="utf-8"))
    _, dst_raw_relpath = relative_artifact_paths(
        settings,
        season_slug,
        to_team,
        to_rival,
        kickoff_date,
        source_match_id,
    )
    provenance = delivery.setdefault("provenance", {})
    provenance["raw_relpath"] = dst_raw_relpath
    delivery["storage_perspective"] = {
        "team_slug": to_team,
        "rival_slug": to_rival,
    }
    _write_json(dst_events, delivery)
    return dst_events, dst_raw
