"""Canonical storage layout and path-recognition helpers for ``lpf.core``.

Layout
------
::

    {data_root}/{year}/events/{torneo}/{team}/{rival}/{jornada}/{match_id}.events.json
    {data_root}/{year}/players/players_{year}.json
    {data_root}/{year}/crests/{team-slug}.{ext}
    {data_root}/events/{year}/...             ← legacy read fallback
    {data_root}/players/players_{year}.json   ← legacy read fallback
    {data_root}/crests/{team-slug}.{ext}      ← legacy read fallback
    {data_root}/catalog.sqlite                ← private to the scraping domain
    {data_root}/logs/                         ← private to the scraping domain
    {data_root}/reports/                      ← private to the scraping domain

Path recognisers
----------------
The ``events/`` tree may contain files from earlier layouts (feature 001,
feature 002).  :func:`is_canonical_layout`, :func:`is_perspective_without_date`
and :func:`is_legacy_date_layout` classify a relative ``(parts,)`` tuple so
that callers can decide how to handle each file (research.md R4).

Recognised layouts:

======  =================================================  =====================
Segs    Form                                               Treatment
======  =================================================  =====================
5       ``{torneo}/{team}/{rival}/{YYYY-MM-DD}/{file}``    Canonical – process
4       ``{torneo}/{team}/{rival}/{file}``                 Skip + warn; unknown
3       ``{torneo}/{YYYY-MM-DD}/{file}``                   Skip + warn; unknown
======  =================================================  =====================

All functions in this module use only the standard library.  No third-party
dependencies are allowed in ``lpf.core``.
"""

from __future__ import annotations

import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_DATE_SEGMENT = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_date_segment(segment: str) -> bool:
    return bool(_DATE_SEGMENT.match(segment))


# ---------------------------------------------------------------------------
# Top-level directory helpers
# ---------------------------------------------------------------------------

def _is_year_name(name: str) -> bool:
    return len(name) == 4 and name.isdigit()


def events_dir(data_root: Path) -> Path:
    """Return the legacy ``events/`` directory for *data_root*."""
    return data_root / "events"


def year_events_dir(data_root: Path, year: int | str) -> Path:
    """Return ``{data_root}/{year}/events``."""
    return data_root / str(year) / "events"


def raw_dir(data_root: Path) -> Path:
    """Return the ``raw/`` directory for *data_root*."""
    return data_root / "raw"


def players_dir(data_root: Path, year: int | str | None = None) -> Path:
    """Return the players directory for *data_root*.

    With *year*, that is ``{data_root}/{year}/players``. Without it, the
    legacy ``{data_root}/players`` folder.
    """
    if year is None:
        return data_root / "players"
    return data_root / str(year) / "players"


def crests_dir(data_root: Path, year: int | str | None = None) -> Path:
    """Return the crests directory for *data_root*.

    With *year*, that is ``{data_root}/{year}/crests``. Without it, the
    legacy ``{data_root}/crests`` folder.
    """
    if year is None:
        return data_root / "crests"
    return data_root / str(year) / "crests"


def catalog_path(data_root: Path) -> Path:
    """Return the catalog SQLite path.

    Private to the scraping domain; the analytics domain MUST NOT read it.
    """
    return data_root / "catalog.sqlite"


def logs_dir(data_root: Path) -> Path:
    """Return the ``logs/`` directory (private to the scraping domain)."""
    return data_root / "logs"


def reports_dir(data_root: Path) -> Path:
    """Return the ``reports/`` directory (private to the scraping domain)."""
    return data_root / "reports"


# ---------------------------------------------------------------------------
# Canonical path construction
# ---------------------------------------------------------------------------

def events_path(
    data_root: Path,
    torneo: str,
    team: str,
    rival: str,
    fecha: str,
    match_id: str,
) -> Path:
    """Construct the canonical events-file path for a match perspective.

    Parameters
    ----------
    data_root:
        Resolved data root (from :mod:`lpf.core.config`).
    torneo:
        Season slug (e.g. ``"liga-profesional-argentina-2026"``).
    team:
        Team slug for the perspective owner.
    rival:
        Opponent team slug.
    fecha:
        Kickoff date in ``YYYY-MM-DD`` format.
    match_id:
        Source match identifier.

    Returns
    -------
    Path
        ``{data_root}/events/{torneo}/{team}/{rival}/{fecha}/{match_id}.events.json``
    """
    return (
        events_dir(data_root) / torneo / team / rival / fecha
        / f"{match_id}.events.json"
    )


def canonical_events_path(
    data_root: Path,
    anio: str,
    torneo: str,
    team: str,
    rival: str,
    jornada: str,
    match_id: str,
) -> Path:
    return (
        year_events_dir(data_root, anio) / torneo / team / rival / jornada
        / f"{match_id}.events.json"
    )


def legacy_events_path(
    data_root: Path,
    anio: str,
    torneo: str,
    team: str,
    rival: str,
    jornada: str,
    match_id: str,
) -> Path:
    """Previous year layout: ``events/{año}/{torneo}/...``."""
    return (
        events_dir(data_root) / anio / torneo / team / rival / jornada
        / f"{match_id}.events.json"
    )


def resolve_events_path(
    data_root: Path,
    anio: str,
    torneo: str,
    team: str,
    rival: str,
    jornada: str,
    match_id: str,
) -> Path:
    """Return the new events path when it exists, otherwise the legacy one."""
    canonical = canonical_events_path(
        data_root, anio, torneo, team, rival, jornada, match_id
    )
    if canonical.is_file():
        return canonical
    legacy = legacy_events_path(
        data_root, anio, torneo, team, rival, jornada, match_id
    )
    if legacy.is_file():
        return legacy
    return canonical


def event_phase_dirs(
    data_root: Path, year: str | int | None = None
) -> list[tuple[str, Path]]:
    """Return ``(año, folder)`` whose children are torneo directories.

    Year-first ``{año}/events`` comes before the legacy ``events/{año}`` tree.
    """
    wanted = str(year) if year is not None else None
    found: list[tuple[str, Path]] = []
    seen: set[Path] = set()

    def add(year_name: str, folder: Path) -> None:
        if wanted is not None and year_name != wanted:
            return
        if not folder.is_dir():
            return
        resolved = folder.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        found.append((year_name, folder))

    if data_root.is_dir():
        children = [data_root / wanted] if wanted else list(data_root.iterdir())
        for child in children:
            if child.is_dir() and _is_year_name(child.name):
                add(child.name, child / "events")
    legacy = events_dir(data_root)
    if legacy.is_dir():
        children = [legacy / wanted] if wanted else list(legacy.iterdir())
        for child in children:
            if child.is_dir() and _is_year_name(child.name):
                add(child.name, child)
    return found


def raw_path(
    data_root: Path,
    torneo: str,
    team: str,
    rival: str,
    fecha: str,
    match_id: str,
) -> Path:
    """Construct the canonical raw-matchevent path for a match perspective.

    Returns
    -------
    Path
        ``{data_root}/raw/{torneo}/{team}/{rival}/{fecha}/{match_id}.matchevent.json``
    """
    return (
        raw_dir(data_root) / torneo / team / rival / fecha
        / f"{match_id}.matchevent.json"
    )


def players_file(data_root: Path, year: int | str) -> Path:
    """Return ``{data_root}/{year}/players/players_{year}.json``."""
    return players_dir(data_root, year) / f"players_{year}.json"


def legacy_players_file(data_root: Path, year: int | str) -> Path:
    """Return the flat ``{data_root}/players/players_{year}.json`` path."""
    return players_dir(data_root) / f"players_{year}.json"


def resolve_players_file(data_root: Path, year: int | str) -> Path:
    """Return the year-folder plantel when it exists, otherwise the flat file."""
    canonical = players_file(data_root, year)
    if canonical.is_file():
        return canonical
    legacy = legacy_players_file(data_root, year)
    if legacy.is_file():
        return legacy
    return canonical


def _crest_suffix(ext: str) -> str:
    return ext.lstrip(".").lower() or "png"


def crest_file(
    data_root: Path, slug: str, ext: str = "png", *, year: int | str
) -> Path:
    """Return ``{data_root}/{year}/crests/{slug}.{ext}``."""
    return crests_dir(data_root, year) / f"{slug}.{_crest_suffix(ext)}"


def legacy_crest_file(data_root: Path, slug: str, ext: str = "png") -> Path:
    """Return the flat ``{data_root}/crests/{slug}.{ext}`` path."""
    return crests_dir(data_root) / f"{slug}.{_crest_suffix(ext)}"


# ---------------------------------------------------------------------------
# Layout recognisers
# ---------------------------------------------------------------------------
# Operate on the *relative* parts tuple produced by:
#     Path(file).relative_to(events_dir(data_root)).parts
# (i.e. the data-root and "events" prefix are already stripped).

def is_canonical_layout(relative_parts: tuple[str, ...]) -> bool:
    """Return ``True`` for the year layout recognised by :func:`is_year_layout`."""
    return is_year_layout(relative_parts)


def _jornada_segment(jornada: str) -> bool:
    if jornada in {"octavos", "cuartos", "semifinal", "final"}:
        return True
    return len(jornada) == 8 and jornada.startswith("fecha-") and jornada[6:].isdigit()


def is_year_layout(relative_parts: tuple[str, ...]) -> bool:
    """Recognise a year-layout events file.

    Five segments are relative to ``{año}/events`` or ``events/{año}``:
    ``(torneo, team, rival, jornada, filename)``. Six segments are the same
    tuple with the year still in front, relative to ``events/``.
    """
    if len(relative_parts) == 6:
        anio, torneo, _team, _rival, jornada, filename = relative_parts
        if not _is_year_name(anio):
            return False
    elif len(relative_parts) == 5:
        torneo, _team, _rival, jornada, filename = relative_parts
    else:
        return False
    if torneo not in {"apertura", "clausura"}:
        return False
    if not filename.endswith(".events.json"):
        return False
    return _jornada_segment(jornada)


def split_year_event_path(
    data_root: Path, path: Path
) -> tuple[str, tuple[str, ...]] | None:
    """Return ``(año, parts under that year's events dir)`` when *path* matches.

    Accepts ``{año}/events/...`` and the legacy ``events/{año}/...``.
    """
    try:
        parts = path.resolve().relative_to(data_root.resolve()).parts
    except ValueError:
        return None
    if (
        len(parts) >= 7
        and _is_year_name(parts[0])
        and parts[1] == "events"
        and is_year_layout(parts[2:])
    ):
        return parts[0], parts[2:]
    if (
        len(parts) >= 7
        and parts[0] == "events"
        and _is_year_name(parts[1])
        and is_year_layout(parts[2:])
    ):
        return parts[1], parts[2:]
    return None


def is_perspective_without_date(relative_parts: tuple[str, ...]) -> bool:
    """Return ``True`` for the transitional 4-segment layout (feature 002).

    Expected form: ``(torneo, team, rival, filename)``

    Files with this layout are **skipped with a warning** and counted as
    ``unknown`` coverage (data-model.md §Layout canónico, research.md R4).
    """
    return len(relative_parts) == 4 and not _is_date_segment(relative_parts[1])


def is_legacy_date_layout(relative_parts: tuple[str, ...]) -> bool:
    """Return ``True`` for the legacy 3-segment date layout (feature 001).

    Expected form: ``(torneo, YYYY-MM-DD, filename)``

    Files with this layout are **skipped with a warning** and counted as
    ``unknown`` coverage (data-model.md §Layout canónico, research.md R4).
    """
    return len(relative_parts) == 3 and _is_date_segment(relative_parts[1])
