"""Canonical storage layout and path-recognition helpers for ``lpf.core``.

Layout
------
::

    {data_root}/events/{torneo}/{team}/{rival}/{fecha}/{match_id}.events.json
    {data_root}/raw/{torneo}/{team}/{rival}/{fecha}/{match_id}.matchevent.json
    {data_root}/players/players_{year}.json   ← scrape squads (+ scrape birthdays dates)
    {data_root}/crests/{team-slug}.{ext}      ← written by scrape crests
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

def events_dir(data_root: Path) -> Path:
    """Return the ``events/`` directory for *data_root*."""
    return data_root / "events"


def raw_dir(data_root: Path) -> Path:
    """Return the ``raw/`` directory for *data_root*."""
    return data_root / "raw"


def players_dir(data_root: Path) -> Path:
    """Return the ``players/`` directory for *data_root*.

    Written by ``lpf scrape squads`` as ``players_{year}.json``. ``lpf scrape
    birthdays`` enriches the same files with ``dateOfBirth``. Analytics reads
    them for name and team-id resolution and MUST NOT write them.
    """
    return data_root / "players"


def crests_dir(data_root: Path) -> Path:
    """Return the ``crests/`` directory for *data_root*.

    Written by ``lpf scrape crests`` (one image per club slug). Analytics
    MUST NOT import scraping to resolve these paths.
    """
    return data_root / "crests"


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
        events_dir(data_root) / anio / torneo / team / rival / jornada
        / f"{match_id}.events.json"
    )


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
    """Return the players file path for the given *year*.

    Produced by ``scrape squads`` and enriched in place by ``scrape birthdays``.

    Returns
    -------
    Path
        ``{data_root}/players/players_{year}.json``
    """
    return players_dir(data_root) / f"players_{year}.json"


def crest_file(data_root: Path, slug: str, ext: str = "png") -> Path:
    """Return the crest image path for a club *slug*.

    Parameters
    ----------
    data_root:
        Resolved data root.
    slug:
        Directory slug for the club (same convention as event folders).
    ext:
        File extension without a leading dot (default ``png``). A leading
        dot is stripped if present.

    Returns
    -------
    Path
        ``{data_root}/crests/{slug}.{ext}``
    """
    suffix = ext.lstrip(".").lower() or "png"
    return crests_dir(data_root) / f"{slug}.{suffix}"


# ---------------------------------------------------------------------------
# Layout recognisers
# ---------------------------------------------------------------------------
# Operate on the *relative* parts tuple produced by:
#     Path(file).relative_to(events_dir(data_root)).parts
# (i.e. the data-root and "events" prefix are already stripped).

def is_canonical_layout(relative_parts: tuple[str, ...]) -> bool:
    """Return ``True`` for the canonical 5-segment perspective layout.

    Expected form: ``(torneo, team, rival, YYYY-MM-DD, filename)``

    This is the only layout that the analysis domain processes normally.
    """
    return (
        len(relative_parts) == 5
        and not _is_date_segment(relative_parts[1])
        and _is_date_segment(relative_parts[3])
    )


def is_year_layout(relative_parts: tuple[str, ...]) -> bool:
    if len(relative_parts) != 6:
        return False
    anio, torneo, _team, _rival, jornada, filename = relative_parts
    if len(anio) != 4 or not anio.isdigit():
        return False
    if torneo not in {"apertura", "clausura"}:
        return False
    if not filename.endswith(".events.json"):
        return False
    if jornada in {"octavos", "cuartos", "semifinal", "final"}:
        return True
    return len(jornada) == 8 and jornada.startswith("fecha-") and jornada[6:].isdigit()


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
