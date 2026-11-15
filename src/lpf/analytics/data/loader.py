"""Event file loading and match discovery."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from lpf.analytics.data.opta.translator import OptaTranslator
from lpf.analytics.data.team_registry import TeamRegistry, slugify_team_name
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.core.config import DataRootOrigin, get_data_root
from lpf.core.coverage import Coverage, CoverageSummary, aggregate_coverage, read_coverage
from lpf.core.paths import (
    canonical_events_path,
    event_phase_dirs,
    events_dir,
    is_legacy_date_layout,
    is_perspective_without_date,
    is_year_layout,
    resolve_events_path,
    split_year_event_path,
)

_slugify_name = slugify_team_name
_DATE_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RONDAS = frozenset({"octavos", "cuartos", "semifinal", "final"})
logger = logging.getLogger(__name__)


def normalize_jornada(fecha: str) -> str:
    if fecha.isdigit():
        return f"fecha-{int(fecha):02d}"
    return fecha


def is_regular_jornada(jornada: str) -> bool:
    return jornada.startswith("fecha-") and jornada[6:].isdigit()


class DataRootError(FileNotFoundError):
    """Resolved data root is missing, empty, or has no data for the selectors.

    Replaces the old ``EnvironmentError`` raised when configuration was
    absent (FR-016).  The message always includes the resolved path and
    cascade origin (``explicit``, ``environment``, or ``default``) when
    ``path`` and ``origin`` are left to the current data root.
    """

    path: Path
    origin: DataRootOrigin

    def __init__(
        self,
        message: str,
        *,
        path: Path | None = None,
        origin: DataRootOrigin | None = None,
    ) -> None:
        resolved_path = path
        resolved_origin = origin
        if resolved_path is None or resolved_origin is None:
            resolution = get_data_root()
            if resolved_path is None:
                resolved_path = resolution.path
            if resolved_origin is None:
                resolved_origin = resolution.origin
            message = (
                f"{message} (data root: {resolved_path}, origin: {resolved_origin.value})"
            )
        super().__init__(message)
        self.path = Path(resolved_path)
        self.origin = resolved_origin


# Exception type. ``raise data_root_error("...")`` fills path and origin.
data_root_error = DataRootError


@dataclass(frozen=True)
class MatchMeta:
    """
    Metadata for a discovered match event file.

    Event files are stored per team perspective under
    ``events/{anio}/{torneo}/{team}/{rival}/{jornada}/``, so ``team`` and
    ``rival`` describe the directory layout, **not** which side played at home.
    The true home and away sides live in the match payload. ``kickoff_date``
    is read from the JSON document.

    ``coverage`` and ``coverage_reason`` come from the delivery document
    (FR-014a, data-model.md).  A missing or unrecognised ``coverage`` field
    is ``Coverage.unknown`` — never treated as complete (FR-014c).
    """

    anio: str
    torneo: str
    team: str
    rival: str
    jornada: str
    kickoff_date: str
    match_id: str
    file_path: Path
    coverage: Coverage
    coverage_reason: str | None

    @property
    def teams(self) -> frozenset[str]:
        """Both team slugs involved in the match."""
        return frozenset({self.team, self.rival})

    def opponent_of(self, equipo: str) -> str:
        """Return the other team's slug."""
        return self.rival if equipo == self.team else self.team


@dataclass(frozen=True)
class _OtherEventFile:
    """Non-canonical ``*.events.json`` kept for coverage aggregation (R4)."""

    path: Path
    season: str
    match_id: str
    teams: frozenset[str] | None


@dataclass
class _EventsIndex:
    """One scan of ``events/``: canonical metas plus leftover paths."""

    root: Path
    canonical: list[MatchMeta]
    others: list[_OtherEventFile]

    @property
    def has_files(self) -> bool:
        return bool(self.canonical or self.others)


class DataLoader:
    """Singleton loader with in-memory match event and discovery caches."""

    _instance: ClassVar[DataLoader | None] = None

    def __init__(self) -> None:
        self._translator = OptaTranslator()
        self._cache: dict[tuple[str, ...], list[CanonicalEvent]] = {}
        self._indexes: dict[Path, _EventsIndex] = {}

    @classmethod
    def get_instance(cls) -> DataLoader:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def clear_cache(self) -> None:
        """Clear event and discovery caches (useful in tests)."""
        self._cache.clear()
        self._indexes.clear()

    def load_match(
        self,
        anio: str,
        torneo: str,
        team: str,
        rival: str,
        jornada: str,
        match_id: str,
    ) -> list[CanonicalEvent]:
        """Load and translate all events for a single match."""
        cache_key = (anio, torneo, team, rival, jornada, match_id)
        if cache_key in self._cache:
            return self._cache[cache_key]

        path = self._resolve_match_path(anio, torneo, team, rival, jornada, match_id)
        payload = json.loads(path.read_text(encoding="utf-8"))
        events = [self._translator.translate(event) for event in payload.get("events", [])]
        self._cache[cache_key] = events
        return events

    def load_match_file(self, path: Path) -> list[CanonicalEvent]:
        """Load events directly from a file path (used by tests)."""
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [self._translator.translate(event) for event in payload.get("events", [])]

    def find_matches(
        self,
        anio: str | None = None,
        torneo: str | None = None,
        team: str | None = None,
        rival: str | None = None,
        jornada: str | None = None,
    ) -> list[MatchMeta]:
        """
        Discover year-layout match files.

        ``torneo`` without ``anio`` is an error. The same ``match_id`` is
        written once per team perspective; results are deduplicated by
        ``(anio, torneo, match_id)``.
        """
        if torneo is not None and anio is None:
            raise ValueError("torneo requiere anio")
        if anio:
            scan_roots = self._year_dirs(anio)
            if not scan_roots:
                return []
        else:
            scan_roots = self._all_event_roots()
        index = self._index_for_roots(scan_roots)
        if (
            anio is None
            and torneo is None
            and team is None
            and rival is None
            and jornada is None
            and not index.has_files
        ):
            raise data_root_error(f"No event data under {index.root}")
        return self._filter_canonical(
            index,
            anio=anio,
            torneo=torneo,
            team=team,
            rival=rival,
            jornada=jornada,
        )

    def resolve_fixture(
        self,
        *,
        anio: str,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str | None = None,
    ) -> MatchMeta:
        matches = self.find_matches(anio=anio, torneo=torneo, team=equipo, rival=rival)
        if fecha is not None:
            jornada = normalize_jornada(fecha)
            chosen = [m for m in matches if m.jornada == jornada]
            if len(chosen) != 1:
                raise data_root_error(
                    f"jornada '{jornada}' no resuelve un único partido "
                    f"({len(chosen)} archivos)"
                )
            return chosen[0]
        regular = [m for m in matches if is_regular_jornada(m.jornada)]
        if len(regular) == 1:
            return regular[0]
        if len(regular) == 0:
            rounds = sorted({m.jornada for m in matches})
            raise data_root_error(
                "no hay fase regular contra ese rival. Rondas: " + (", ".join(rounds) or "ninguna")
            )
        found = ", ".join(sorted(m.jornada for m in regular))
        raise data_root_error(f"hay más de una jornada regular ({found}). Indicá fecha")

    def summarize_coverage(
        self,
        *,
        anio: str | None = None,
        equipo: str | None = None,
        torneo: str | None = None,
        partido: str | None = None,
        partidos: Sequence[str] | None = None,
    ) -> CoverageSummary:
        """Aggregate delivery coverage for the resolved analysis scope.

        Canonical files contribute the ``coverage`` field from ``MatchMeta``.
        Non-canonical paths (3- or 4-segment, or unrecognised) that fall
        inside the same selectors are counted as :attr:`Coverage.unknown`
        (research.md R4, FR-014c).  Each ``(torneo, match_id)`` is counted
        once; a canonical copy wins over a legacy path with the same id.
        """
        match_ids: set[str] | None = None
        if partidos is not None:
            match_ids = set(partidos)
        elif partido:
            match_ids = {partido}

        if match_ids is not None:
            scoped = self._coverage_from_located_ids(
                match_ids, anio=anio, torneo=torneo, equipo=equipo
            )
            if scoped is not None:
                return scoped

        return self._coverage_from_index(
            self._index_for_selectors(anio, torneo, equipo),
            equipo=equipo,
            torneo=torneo,
            match_ids=match_ids,
        )

    @staticmethod
    def _coverage_selectors_match(
        *,
        torneo: str | None,
        equipo: str | None,
        match_ids: set[str] | None,
        season: str,
        match_id: str,
        teams: frozenset[str] | None,
    ) -> bool:
        if torneo and season != torneo:
            return False
        if match_ids is not None and match_id not in match_ids:
            return False
        if equipo:
            if teams is None:
                return False
            if equipo not in teams:
                return False
        return True

    def list_torneos(self) -> list[str]:
        """Return season and year directory names under the data root."""
        root = self._data_root()
        names: set[str] = set()
        events_root = events_dir(root)
        if events_root.is_dir():
            names.update(path.name for path in events_root.iterdir() if path.is_dir())
        names.update(year for year, _base in event_phase_dirs(root))
        if not names and not events_root.is_dir() and not event_phase_dirs(root):
            raise data_root_error(f"No events directory at {events_root}")
        return sorted(names)

    def require_torneo(self, torneo: str, *, anio: str | None = None) -> list[str]:
        """Return known season slugs, raising if *torneo* is not among them."""
        data_root = self._data_root()
        if anio is not None:
            if any((base / torneo).is_dir() for _year, base in event_phase_dirs(data_root, anio)):
                return [torneo]
            raise data_root_error(
                f"Unknown torneo '{torneo}' for anio '{anio}'."
            )
        if torneo in {"apertura", "clausura"}:
            years = sorted(
                year
                for year, base in event_phase_dirs(data_root)
                if (base / torneo).is_dir()
            )
            if years:
                return years
        available = self.list_torneos()
        if torneo not in available:
            raise data_root_error(
                f"Unknown torneo '{torneo}'. "
                f"Available tournaments: {', '.join(available)}"
            )
        return available

    def list_teams(
        self, torneo: str | None = None, *, anio: str | None = None
    ) -> list[str]:
        """Return unique team slugs, optionally scoped to one year and phase.

        Slugs come from directory names under ``events/``, not from parsing
        every ``*.events.json``. Year layout is
        ``events/{anio}/{torneo}/{equipo}/{rival}``.
        """
        events_root = events_dir(self._data_root())
        teams: set[str] = set()

        def add_club_dir(phase: Path) -> None:
            if not phase.is_dir():
                return
            for child in phase.iterdir():
                if not child.is_dir() or _DATE_DIR.match(child.name):
                    continue
                teams.add(child.name)
                for rival_dir in child.iterdir():
                    if rival_dir.is_dir() and not _DATE_DIR.match(rival_dir.name):
                        teams.add(rival_dir.name)

        def year_dirs() -> list[Path]:
            return self._year_dirs(anio)

        if anio or (torneo in {"apertura", "clausura"}):
            for year in year_dirs():
                if torneo:
                    add_club_dir(year / torneo)
                else:
                    for phase in year.iterdir():
                        if phase.is_dir():
                            add_club_dir(phase)
            if teams or anio:
                return sorted(teams)

        if events_root.is_dir():
            if torneo:
                add_club_dir(events_root / torneo)
                return sorted(teams)
            for season in events_root.iterdir():
                if season.is_dir():
                    add_club_dir(season)
        return sorted(teams)

    def load_events_for_equipo(
        self,
        equipo: str,
        torneo: str | None = None,
        partido: str | None = None,
        *,
        anio: str | None = None,
    ) -> tuple[list[CanonicalEvent], str]:
        """
        Load all canonical events for a team across the resolved scope.

        Returns
        -------
        events : list[CanonicalEvent]
            All events belonging to ``equipo`` in the selected scope.
        scope : str
            One of ``"team"``, ``"tournament"``, or ``"match"``.

        """
        own, _, scope = self.load_events_with_rival(
            equipo, torneo=torneo, partido=partido, anio=anio
        )
        return own, scope

    def load_events_with_rival(
        self,
        equipo: str,
        torneo: str | None = None,
        partido: str | None = None,
        *,
        anio: str | None = None,
    ) -> tuple[list[CanonicalEvent], list[CanonicalEvent], str]:
        """
        Load canonical events split between ``equipo`` and its opponents.

        Returns
        -------
        own_events : list[CanonicalEvent]
            Events belonging to ``equipo``.
        rival_events : list[CanonicalEvent]
            Events belonging to the opposing team in each resolved match.
        scope : str
            One of ``"team"``, ``"tournament"``, or ``"match"``.

        """
        matches = self._matches_for_equipo(
            equipo, anio=anio, torneo=torneo, partido=partido
        )

        if partido:
            if not matches:
                raise data_root_error(
                    f"partido '{partido}' not found for equipo '{equipo}'"
                    + (f" in torneo '{torneo}'" if torneo else "")
                )
            if len(matches) > 1 and not torneo:
                raise ValueError(
                    f"Ambiguous partido '{partido}'. Supply torneo for disambiguation."
                )
            matches = [matches[0]]

        if not matches:
            raise self._no_data_for_equipo(equipo, torneo=torneo, partido=partido)

        scope = "match" if partido else ("tournament" if torneo else "team")

        own_events: list[CanonicalEvent] = []
        rival_events: list[CanonicalEvent] = []
        for meta in matches:
            payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
            team_id = self._resolve_team_id(payload, equipo, meta)
            if team_id is None:
                logger.warning(
                    "Skipping match %s: could not resolve team_id for equipo '%s'",
                    meta.match_id,
                    equipo,
                )
                continue
            cache_key = (
                meta.anio,
                meta.torneo,
                meta.team,
                meta.rival,
                meta.jornada,
                meta.match_id,
            )
            if cache_key in self._cache:
                translated = self._cache[cache_key]
            else:
                translated = self._with_shot_context(
                    [self._translator.translate(e) for e in payload.get("events", [])],
                    meta,
                    payload,
                )
                self._cache[cache_key] = translated
            for event in translated:
                if event.team_id == team_id:
                    own_events.append(event)
                elif event.team_id:
                    rival_events.append(event)

        return own_events, rival_events, scope

    def years_for_equipo_scope(
        self,
        equipo: str,
        torneo: str | None = None,
        partido: str | None = None,
        *,
        anio: str | None = None,
    ) -> set[int]:
        """Return calendar years for matches in an equipo scope."""
        if partido:
            matches = self._locate_partido(
                partido, anio=anio, torneo=torneo, equipo=equipo
            )
            if not matches:
                matches = [
                    meta
                    for meta in self.find_matches(anio=anio, torneo=torneo, team=equipo)
                    if meta.match_id == partido
                ]
        else:
            matches = self.find_matches(anio=anio, torneo=torneo, team=equipo)
        years: set[int] = set()
        for meta in matches:
            if meta.anio.isdigit():
                years.add(int(meta.anio))
            elif len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit():
                years.add(int(meta.kickoff_date[:4]))
        return years

    def resolve_match_for_equipo(
        self,
        equipo: str,
        partido: str,
        torneo: str | None = None,
        *,
        anio: str | None = None,
    ) -> MatchMeta:
        """Return match metadata, validating that ``equipo`` is involved."""
        matches = self._locate_partido(
            partido, anio=anio, torneo=torneo, equipo=equipo
        )
        if not matches:
            matches = [
                meta
                for meta in self.find_matches(anio=anio, torneo=torneo, team=equipo)
                if meta.match_id == partido
            ]
        if not matches:
            available = self.list_teams()
            if equipo not in available:
                raise self._no_data_for_equipo(equipo, torneo=torneo, partido=partido)
            raise data_root_error(
                f"partido '{partido}' does not involve equipo '{equipo}'"
                + (f" in torneo '{torneo}'" if torneo else "")
            )
        if len(matches) > 1 and not torneo:
            raise ValueError(
                f"Ambiguous partido '{partido}'. Supply torneo for disambiguation."
            )
        return matches[0]

    def venue_slugs(self, meta: MatchMeta) -> tuple[str, str] | None:
        """Return ``(home_slug, away_slug)`` from the match payload, if present."""
        payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
        home = slugify_team_name(str(payload.get("home_team") or ""))
        away = slugify_team_name(str(payload.get("away_team") or ""))
        if not home or not away:
            return None
        return home, away

    def load_full_match_events(self, meta: MatchMeta) -> list[CanonicalEvent]:
        """Load, translate, and annotate every event in a match."""
        payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
        events = [self._translator.translate(event) for event in payload.get("events", [])]
        return self._with_shot_context(events, meta, payload)

    def _with_shot_context(
        self,
        events: list[CanonicalEvent],
        meta: MatchMeta,
        payload: dict,
    ) -> list[CanonicalEvent]:
        """Set last action and home/away on the full match, before any team filter.

        Imported inside the method so loading events does not import sklearn
        at module import time. A missing home side still records last action;
        ``is_home`` stays unset and prediction treats that shot as away.
        """
        from lpf.analytics.analysis.xg_model import annotate_shot_context

        home_slug = slugify_team_name(str(payload.get("home_team") or ""))
        home_id = self._resolve_team_id(payload, home_slug, meta) if home_slug else None
        return annotate_shot_context(events, home_id)

    def team_id_for_match(self, meta: MatchMeta, equipo: str) -> str:
        """Resolve the Opta ``team_id`` for ``equipo`` in a match file."""
        payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
        team_id = self._resolve_team_id(payload, equipo, meta)
        if team_id is None:
            raise ValueError(
                f"Could not resolve team_id for equipo '{equipo}' in match '{meta.match_id}'"
            )
        return team_id

    def load_all_match_batches(self) -> list[tuple[list[CanonicalEvent], str]]:
        """Load full event lists for every match in the configured dataset."""
        batches: list[tuple[list[CanonicalEvent], str]] = []
        for meta in self.find_matches():
            batches.append((self.load_full_match_events(meta), meta.match_id))
        return batches

    def load_tournament_team_data(
        self, torneo: str, *, anio: str
    ) -> tuple[dict[str, list[CanonicalEvent]], dict[str, int]]:
        """
        Aggregate canonical events and match counts per team for one tournament.

        Returns
        -------
        team_events : dict[str, list[CanonicalEvent]]
            Events keyed by directory team slug.
        match_counts : dict[str, int]
            Matches played per team slug.

        """
        team_events: dict[str, list[CanonicalEvent]] = {}
        match_counts: dict[str, int] = {}

        for meta in self.find_matches(anio=anio, torneo=torneo):
            payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
            events = self.load_full_match_events(meta)

            for team_slug in sorted(meta.teams):
                team_id = self._resolve_team_id(payload, team_slug, meta)
                if team_id is None:
                    continue
                team_events.setdefault(team_slug, [])
                team_events[team_slug].extend(
                    event for event in events if event.team_id == team_id
                )
                match_counts[team_slug] = match_counts.get(team_slug, 0) + 1

        return team_events, match_counts

    def _resolve_team_id(
        self, payload: dict, equipo_slug: str, meta: MatchMeta
    ) -> str | None:
        """
        Map a directory team slug to the Opta ``team_id`` for one match file.

        The squad files are authoritative because they pair each ``team_id``
        with the team's display names. Match files carry no such mapping: the
        order of their team-setup events is *not* home-then-away, so it cannot
        be used to tell the two sides apart.
        """
        team_ids = self._team_ids_in_order(payload)

        registry = TeamRegistry.get_instance()
        year = self._year_of(meta)
        if year is not None:
            resolved = registry.team_id_for_slug(equipo_slug, year)
            if resolved and resolved in team_ids:
                return resolved

        if len(team_ids) == 1:
            return team_ids[0]

        # Fallback for datasets without squad files: trust the payload's
        # declared home/away names paired with team-setup event order.
        home_slug = slugify_team_name(str(payload.get("home_team", "")))
        away_slug = slugify_team_name(str(payload.get("away_team", "")))
        setups = [
            str(e["team_id"])
            for e in payload.get("events", [])
            if e.get("type_id") == 34 and e.get("team_id")
        ]
        if len(setups) >= 2:
            if equipo_slug == home_slug:
                return setups[0]
            if equipo_slug == away_slug:
                return setups[1]

        return None

    @staticmethod
    def _team_ids_in_order(payload: dict) -> list[str]:
        """Unique ``team_id`` values in order of first appearance."""
        ordered: list[str] = []
        seen: set[str] = set()
        for event in payload.get("events", []):
            tid = event.get("team_id")
            if tid and str(tid) not in seen:
                seen.add(str(tid))
                ordered.append(str(tid))
        return ordered

    @staticmethod
    def _year_of(meta: MatchMeta) -> int | None:
        try:
            return int(meta.kickoff_date[:4])
        except (TypeError, ValueError):
            return None

    def _matches_for_equipo(
        self,
        equipo: str,
        *,
        anio: str | None,
        torneo: str | None,
        partido: str | None,
    ) -> list[MatchMeta]:
        if partido:
            located = self._locate_partido(
                partido, anio=anio, torneo=torneo, equipo=equipo
            )
            if located:
                return located
            return [
                meta
                for meta in self.find_matches(anio=anio, torneo=torneo, team=equipo)
                if meta.match_id == partido
            ]
        return self.find_matches(anio=anio, torneo=torneo, team=equipo)

    def _locate_partido(
        self,
        partido: str,
        *,
        anio: str | None,
        torneo: str | None,
        equipo: str | None,
    ) -> list[MatchMeta]:
        """Resolve a match id via the year layout without indexing all files.

        Layout: ``{anio}/events/{torneo}/{equipo}/{rival}/{jornada}/{partido}.events.json``.
        """
        filename = f"{partido}.events.json"
        paths: list[Path] = []
        for base in self._year_dirs(anio):
            if anio and torneo and equipo:
                team_dir = base / torneo / equipo
                if team_dir.is_dir():
                    paths.extend(sorted(team_dir.glob(f"*/*/{filename}")))
            elif anio and torneo:
                season_dir = base / torneo
                if season_dir.is_dir():
                    paths.extend(sorted(season_dir.glob(f"*/*/*/{filename}")))
            elif equipo:
                paths.extend(sorted(base.glob(f"*/{equipo}/*/*/{filename}")))
                paths.extend(sorted(base.glob(f"*/*/{equipo}/*/{filename}")))
            else:
                paths.extend(sorted(base.glob(f"*/*/*/*/{filename}")))
        if not paths:
            return []

        seen: set[tuple[str, str]] = set()
        matches: list[MatchMeta] = []
        for path in paths:
            meta = self._meta_from_path(path)
            if meta is None:
                continue
            if equipo and equipo not in meta.teams:
                continue
            key = (meta.anio, meta.torneo, meta.match_id)
            if key in seen:
                continue
            seen.add(key)
            matches.append(meta)
        return matches

    def _coverage_from_located_ids(
        self,
        match_ids: set[str],
        *,
        anio: str | None,
        torneo: str | None,
        equipo: str | None,
    ) -> CoverageSummary | None:
        """Coverage for known match ids via directory glob, or ``None`` to scan."""
        found: list[MatchMeta] = []
        for match_id in match_ids:
            found.extend(
                self._locate_partido(
                    match_id, anio=anio, torneo=torneo, equipo=equipo
                )
            )
        if {meta.match_id for meta in found} != match_ids:
            return None
        return self._coverage_from_metas(
            found, equipo=equipo, torneo=torneo, match_ids=match_ids
        )

    def _coverage_from_metas(
        self,
        metas: list[MatchMeta],
        *,
        equipo: str | None,
        torneo: str | None,
        match_ids: set[str] | None,
    ) -> CoverageSummary:
        coverages: list[Coverage] = []
        seen: set[tuple[str, str, str]] = set()
        for meta in metas:
            key = (meta.anio, meta.torneo, meta.match_id)
            if key in seen:
                continue
            if not self._coverage_selectors_match(
                torneo=torneo,
                equipo=equipo,
                match_ids=match_ids,
                season=meta.torneo,
                match_id=meta.match_id,
                teams=meta.teams,
            ):
                continue
            seen.add(key)
            coverages.append(meta.coverage)
        return aggregate_coverage(coverages)

    def _coverage_from_index(
        self,
        index: _EventsIndex,
        *,
        equipo: str | None,
        torneo: str | None,
        match_ids: set[str] | None,
    ) -> CoverageSummary:
        coverages: list[Coverage] = []
        seen: set[tuple[str, str, str]] = set()
        for meta in index.canonical:
            key = (meta.anio, meta.torneo, meta.match_id)
            if key in seen:
                continue
            if not self._coverage_selectors_match(
                torneo=torneo,
                equipo=equipo,
                match_ids=match_ids,
                season=meta.torneo,
                match_id=meta.match_id,
                teams=meta.teams,
            ):
                continue
            seen.add(key)
            coverages.append(meta.coverage)
        for other in index.others:
            key = (other.season, other.match_id)
            if key in seen:
                continue
            if not self._coverage_selectors_match(
                torneo=torneo,
                equipo=equipo,
                match_ids=match_ids,
                season=other.season,
                match_id=other.match_id,
                teams=other.teams,
            ):
                continue
            seen.add(key)
            coverages.append(Coverage.unknown)
        return aggregate_coverage(coverages)

    def _filter_canonical(
        self,
        index: _EventsIndex,
        *,
        anio: str | None,
        torneo: str | None,
        team: str | None,
        rival: str | None = None,
        jornada: str | None = None,
    ) -> list[MatchMeta]:
        seen: set[tuple[str, str, str]] = set()
        matches: list[MatchMeta] = []
        for meta in index.canonical:
            if anio is not None and meta.anio != anio:
                continue
            if torneo is not None and meta.torneo != torneo:
                continue
            if team is not None and team not in (meta.team, meta.rival):
                continue
            if rival is not None and rival not in (meta.team, meta.rival):
                continue
            if jornada is not None and meta.jornada != jornada:
                continue
            key = (meta.anio, meta.torneo, meta.match_id)
            if key in seen:
                continue
            seen.add(key)
            matches.append(meta)
        return matches

    def _data_root(self) -> Path:
        resolution = get_data_root()
        root = resolution.path
        if not root.exists():
            raise data_root_error("Data root does not exist")
        return root

    def _year_dirs(self, anio: str | None) -> list[Path]:
        return [base for _year, base in event_phase_dirs(self._data_root(), anio)]

    def _all_event_roots(self) -> list[Path]:
        """Legacy ``events/`` plus year-first ``{año}/events`` folders."""
        root = self._data_root()
        events_root = events_dir(root)
        roots: list[Path] = []
        if events_root.is_dir():
            roots.append(events_root)
        for _year, base in event_phase_dirs(root):
            if events_root not in base.parents and base not in roots:
                roots.append(base)
        if not roots:
            raise data_root_error(f"No events directory at {events_root}")
        return roots

    def _index_for_roots(self, roots: list[Path]) -> _EventsIndex:
        if not roots:
            return _EventsIndex(root=events_dir(self._data_root()), canonical=[], others=[])
        if len(roots) == 1:
            return self._get_index(roots[0])
        canonical: list[MatchMeta] = []
        others: list[_OtherEventFile] = []
        for root in roots:
            index = self._get_index(root)
            canonical.extend(index.canonical)
            others.extend(index.others)
        return _EventsIndex(root=roots[0], canonical=canonical, others=others)

    def _scan_roots(
        self, anio: str | None, torneo: str | None, team: str | None
    ) -> list[Path]:
        """Roots for coverage. Canonical files live under a year's events dir."""
        events_root = events_dir(self._data_root())
        years = self._year_dirs(anio)
        roots: list[Path] = []
        if torneo and team:
            roots = [
                year / torneo / team
                for year in years
                if (year / torneo / team).is_dir()
            ]
        elif torneo:
            roots = [year / torneo for year in years if (year / torneo).is_dir()]
        elif team:
            for year in years:
                for phase in year.iterdir():
                    club = phase / team
                    if phase.is_dir() and club.is_dir():
                        roots.append(club)
        elif anio:
            roots = list(years)
        else:
            return self._all_event_roots()

        if roots:
            return roots
        if events_root.is_dir():
            if torneo and team:
                legacy = events_root / torneo / team
                return [legacy] if legacy.is_dir() else []
            if torneo:
                legacy = events_root / torneo
                return [legacy] if legacy.is_dir() else []
            if team:
                return sorted(
                    season / team
                    for season in events_root.iterdir()
                    if season.is_dir()
                    and not (len(season.name) == 4 and season.name.isdigit())
                    and (season / team).is_dir()
                )
        return [events_root] if events_root.is_dir() else []

    def _index_for_selectors(
        self, anio: str | None, torneo: str | None, team: str | None
    ) -> _EventsIndex:
        roots = self._scan_roots(anio, torneo, team)
        if not roots:
            return _EventsIndex(
                root=self._events_root(), canonical=[], others=[]
            )
        if len(roots) == 1:
            return self._get_index(roots[0])
        canonical: list[MatchMeta] = []
        others: list[_OtherEventFile] = []
        for root in roots:
            index = self._get_index(root)
            canonical.extend(index.canonical)
            others.extend(index.others)
        return _EventsIndex(root=roots[0], canonical=canonical, others=others)

    def _locate_fixture(
        self,
        *,
        season_slug: str | None,
        team: str,
        rival: str,
        kickoff_date: str,
    ) -> list[MatchMeta]:
        """Resolve a fixture folder without walking the rest of ``events/``."""
        events_root = events_dir(self._data_root())
        if season_slug:
            season_dirs = [events_root / season_slug]
        else:
            season_dirs = (
                [path for path in events_root.iterdir() if path.is_dir()]
                if events_root.is_dir()
                else []
            )

        paths: list[Path] = []
        for season_dir in season_dirs:
            if not season_dir.is_dir():
                continue
            for left, right in ((team, rival), (rival, team)):
                folder = season_dir / left / right / kickoff_date
                if folder.is_dir():
                    paths.extend(sorted(folder.glob("*.events.json")))

        seen: set[tuple[str, str]] = set()
        matches: list[MatchMeta] = []
        for path in paths:
            meta = self._meta_from_path(path)
            if meta is None:
                continue
            if team not in meta.teams or rival not in meta.teams:
                continue
            key = (meta.anio, meta.torneo, meta.match_id)
            if key in seen:
                continue
            seen.add(key)
            matches.append(meta)
        return matches

    def _get_index(self, scan_root: Path | None = None) -> _EventsIndex:
        root = events_dir(self._data_root()) if scan_root is None else scan_root
        cached = self._indexes.get(root)
        if cached is not None:
            return cached
        index = self._build_index(root)
        self._indexes[root] = index
        return index

    def _build_index(self, scan_root: Path) -> _EventsIndex:
        data_root = self._data_root()
        events_root = events_dir(data_root)
        if not scan_root.is_dir():
            return _EventsIndex(root=scan_root, canonical=[], others=[])
        paths = sorted(scan_root.rglob("*.events.json"))
        canonical: list[MatchMeta] = []
        others: list[_OtherEventFile] = []
        for path in paths:
            split = split_year_event_path(data_root, path)
            if split is not None:
                anio, tail = split
                meta = self._meta_from_parts(path, anio, tail)
                if meta is not None:
                    canonical.append(meta)
                continue
            if not events_root.is_dir():
                continue
            try:
                parts = path.relative_to(events_root).parts
            except ValueError:
                continue
            if is_year_layout(parts):
                continue
            self._warn_non_canonical(path, parts)
            if not parts:
                continue
            season = parts[0]
            match_id = parts[-1].replace(".events.json", "")
            if is_perspective_without_date(parts):
                teams: frozenset[str] | None = frozenset({parts[1], parts[2]})
            else:
                teams = None
            others.append(
                _OtherEventFile(
                    path=path,
                    season=season,
                    match_id=match_id,
                    teams=teams,
                )
            )
        return _EventsIndex(root=scan_root, canonical=canonical, others=others)

    def _events_root(self) -> Path:
        """Return the legacy ``events/`` directory, requiring some events tree."""
        root = self._data_root()
        events = events_dir(root)
        if events.is_dir() or event_phase_dirs(root):
            return events
        raise data_root_error(f"No events directory at {events}")

    def _require_populated_events_root(self) -> Path:
        root = self._data_root()
        events = self._events_root()
        has_legacy = events.is_dir() and next(events.rglob("*.events.json"), None) is not None
        has_year = any(
            next(base.rglob("*.events.json"), None) is not None
            for _year, base in event_phase_dirs(root)
        )
        if not has_legacy and not has_year:
            raise data_root_error(f"No event data under {events if events.is_dir() else root}")
        return events

    def _no_data_for_equipo(
        self,
        equipo: str,
        *,
        torneo: str | None = None,
        partido: str | None = None,
    ) -> DataRootError:
        available = self.list_teams()
        if equipo not in available:
            return data_root_error(
                f"Unknown equipo '{equipo}'. "
                f"Available teams: {', '.join(available)}"
            )
        reason = f"No event data for equipo '{equipo}'"
        if torneo:
            reason += f" in torneo '{torneo}'"
        if partido:
            reason += f", partido '{partido}'"
        return data_root_error(reason)

    def _resolve_match_path(
        self,
        anio: str,
        torneo: str,
        team: str,
        rival: str,
        jornada: str,
        match_id: str,
    ) -> Path:
        data_root = get_data_root().path
        path = resolve_events_path(
            data_root, anio, torneo, team, rival, jornada, match_id
        )
        if path.is_file():
            return path

        alt_path = resolve_events_path(
            data_root, anio, torneo, rival, team, jornada, match_id
        )
        if alt_path.is_file():
            return alt_path

        missing = canonical_events_path(
            data_root, anio, torneo, team, rival, jornada, match_id
        )
        raise FileNotFoundError(f"Match file not found for match_id={match_id}: {missing}")

    def _warn_non_canonical(self, path: Path, parts: tuple[str, ...]) -> None:
        if is_perspective_without_date(parts):
            reason = "perspective layout without date (4 segments)"
        elif is_legacy_date_layout(parts):
            reason = "legacy date layout (3 segments)"
        else:
            reason = f"unrecognised layout ({len(parts)} segments)"
        logger.warning(
            "Skipping non-canonical event file (%s): %s",
            reason,
            path,
        )

    def _meta_from_parts(
        self, path: Path, anio: str, parts: tuple[str, ...]
    ) -> MatchMeta | None:
        if len(parts) != 5 or not is_year_layout(parts):
            return None
        torneo, team, rival, jornada, filename = parts
        match_id = filename.replace(".events.json", "")
        coverage, coverage_reason = self._read_delivery_coverage(path)
        return MatchMeta(
            anio=anio,
            torneo=torneo,
            team=team,
            rival=rival,
            jornada=jornada,
            kickoff_date=self._kickoff_date(path),
            match_id=match_id,
            file_path=path,
            coverage=coverage,
            coverage_reason=coverage_reason,
        )

    def _meta_from_path(self, path: Path) -> MatchMeta | None:
        """Return match metadata for a canonical events path, or skip others."""
        split = split_year_event_path(self._data_root(), path)
        if split is None:
            logger.warning("Skipping event file outside year layout: %s", path)
            return None
        anio, parts = split
        return self._meta_from_parts(path, anio, parts)

    @staticmethod
    def _kickoff_date(path: Path) -> str:
        """Read ``kickoff_date`` from the delivery document."""
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return ""
        if not isinstance(payload, dict):
            return ""
        kickoff = payload.get("kickoff_date")
        return kickoff if isinstance(kickoff, str) else ""

    @staticmethod
    def _read_delivery_coverage(path: Path) -> tuple[Coverage, str | None]:
        """Read ``coverage`` / ``coverage_reason`` from a delivery document."""
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Could not read coverage from %s", path)
            return Coverage.unknown, None
        if not isinstance(payload, dict):
            return Coverage.unknown, None
        reason = payload.get("coverage_reason")
        if not isinstance(reason, str) or not reason:
            reason = None
        return read_coverage(payload), reason
