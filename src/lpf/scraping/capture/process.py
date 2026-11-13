"""Orchestrate capture → normalize → store → catalog for one match."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import typer

from lpf.scraping.capture.matchevent import (
    MatcheventCaptureError,
    MatcheventNotFoundError,
    capture_matchevent_payload,
)
from lpf.scraping.catalog.db import Catalog, settings_relative
from lpf.scraping.catalog.models import Coverage, MatchStatus, RunCounters
from lpf.scraping.domain.names import (
    TeamSlugRegistry,
    slugify_team,
)
from lpf.scraping.domain.perspectives import perspectives_for_match
from lpf.scraping.domain.stage import (
    MatchPlacement,
    StageClassificationError,
    placement_from_match_info,
)
from lpf.scraping.logutil import RunLogger
from lpf.scraping.normalize.events import (
    build_delivery_document,
    extract_raw_events,
    metadata_from_payload,
    patch_delivery_official_scores,
    sha256_json,
)
from lpf.scraping.normalize.quality import compute_quality_flags
from lpf.scraping.settings import Settings
from lpf.scraping.store.json_layout import (
    CompleteFileExistsError,
    copy_perspective_events,
    write_perspective_events,
)


class ProcessOutcome(StrEnum):
    SKIP = "SKIP"
    OK = "OK"
    FAIL = "FAIL"


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@dataclass
class ProcessResult:
    outcome: ProcessOutcome
    source_match_id: str | None = None
    coverage: Coverage | None = None
    message: str = ""
    event_count: int = 0
    perspective_stats: RunCounters = field(default_factory=RunCounters)


def _progress(message: str) -> None:
    """Write FETCH / SKIP / FAIL (and other progress) to stderr (FR-008b)."""
    typer.echo(message, err=True)


@dataclass
class BatchProcessResult:
    counters: RunCounters = field(default_factory=RunCounters)
    errors: list[tuple[str, ...]] = field(default_factory=list)
    aborted: bool = False


class _TorneoFiltered(Exception):
    """``placement.torneo`` does not match ``--torneo``. Not a classification error."""

    def __init__(self, torneo: str) -> None:
        self.torneo = torneo
        super().__init__(torneo)


class _RateLimiter:
    """Enforce minimum delay between match page opens."""

    def __init__(self, delay_seconds: float) -> None:
        self.delay_seconds = max(0.0, delay_seconds)
        self._lock = threading.Lock()
        self._last_open = 0.0

    def wait(self) -> None:
        if self.delay_seconds <= 0:
            return
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_open
            if elapsed < self.delay_seconds:
                time.sleep(self.delay_seconds - elapsed)
            self._last_open = time.monotonic()


def _team_filter_set(settings: Settings) -> set[str] | None:
    if not settings.team_filter:
        return None
    return set(settings.team_filter)


def _format_perspective_paths(perspectives: list[tuple[str, str]]) -> str:
    return ", ".join(f"{team}/{rival}" for team, rival in perspectives)


def _merge_perspective_stats(target: RunCounters, source: RunCounters) -> None:
    target.perspectives_seen += source.perspectives_seen
    target.perspectives_skipped_complete += source.perspectives_skipped_complete
    target.perspectives_attempted += source.perspectives_attempted
    target.perspectives_complete += source.perspectives_complete
    target.perspectives_partial += source.perspectives_partial
    target.perspectives_missing += source.perspectives_missing


def _build_perspective_stats(
    in_scope: list[tuple[str, str]],
    *,
    skipped_complete: list[tuple[str, str]],
    succeeded: list[tuple[str, str]],
    failed: list[tuple[str, str]],
    failed_coverage: Coverage = Coverage.MISSING,
) -> RunCounters:
    stats = RunCounters()
    stats.perspectives_seen = len(in_scope)
    stats.perspectives_skipped_complete = len(skipped_complete)
    stats.perspectives_attempted = len(succeeded) + len(failed)
    stats.perspectives_complete = len(succeeded)
    if failed_coverage == Coverage.PARTIAL:
        stats.perspectives_partial = len(failed)
    else:
        stats.perspectives_missing = len(failed)
    return stats


def _skipped_perspectives_in_scope(
    catalog: Catalog,
    source_match_id: str,
    in_scope: list[tuple[str, str]],
) -> list[tuple[str, str]]:
    return [
        (team_slug, rival_slug)
        for team_slug, rival_slug in in_scope
        if catalog.is_perspective_skippable(source_match_id, team_slug, rival_slug)
    ]


def _perspective_stats_for_fully_skipped_match(
    catalog: Catalog,
    source_match_id: str,
    *,
    team_filter: list[str] | None = None,
) -> RunCounters:
    row = catalog.get_match(source_match_id)
    if not row:
        return RunCounters()
    home_slug = row.get("home_team_slug") or slugify_team(str(row["home_team"]))
    away_slug = row.get("away_team_slug") or slugify_team(str(row["away_team"]))
    in_scope = _perspectives_in_scope(
        str(home_slug), str(away_slug), team_filter
    )
    skipped = _skipped_perspectives_in_scope(catalog, source_match_id, in_scope)
    return _build_perspective_stats(
        in_scope,
        skipped_complete=skipped,
        succeeded=[],
        failed=[],
    )


def _in_scope_for_match(
    catalog: Catalog,
    source_match_id: str,
    *,
    team_filter: list[str] | None = None,
    home_slug: str | None = None,
    away_slug: str | None = None,
) -> list[tuple[str, str]]:
    if home_slug and away_slug:
        return _perspectives_in_scope(home_slug, away_slug, team_filter)
    row = catalog.get_match(source_match_id)
    if not row:
        return []
    resolved_home = row.get("home_team_slug") or slugify_team(str(row["home_team"]))
    resolved_away = row.get("away_team_slug") or slugify_team(str(row["away_team"]))
    return _perspectives_in_scope(
        str(resolved_home), str(resolved_away), team_filter
    )


def _contestants_from_payload(
    payload: dict[str, Any],
) -> tuple[str, str, str | None, str | None]:
    match_info = payload.get("matchInfo") or {}
    home = ""
    away = ""
    home_id: str | None = None
    away_id: str | None = None
    for team in match_info.get("contestant") or []:
        if not isinstance(team, dict):
            continue
        name = str(team.get("name") or team.get("shortName") or "")
        team_id = team.get("id")
        contestant_id = str(team_id) if team_id else None
        position = str(team.get("position") or "").lower()
        if position == "home":
            home = name
            home_id = contestant_id
        elif position == "away":
            away = name
            away_id = contestant_id
    return home, away, home_id, away_id


def _slugs_from_payload(
    payload: dict[str, Any],
    registry: TeamSlugRegistry | None = None,
) -> tuple[str, str]:
    reg = registry or TeamSlugRegistry()
    home, away, home_id, away_id = _contestants_from_payload(payload)
    return reg.slug_for(home, home_id), reg.slug_for(away, away_id)


def _slugs_for_match(
    catalog: Catalog,
    source_match_id: str | None,
    payload: dict[str, Any] | None = None,
) -> tuple[str, str]:
    row = catalog.get_match(source_match_id) if source_match_id else None
    if row and row.get("home_team_slug") and row.get("away_team_slug"):
        return str(row["home_team_slug"]), str(row["away_team_slug"])
    if payload:
        return _slugs_from_payload(payload)
    if row:
        return slugify_team(str(row["home_team"])), slugify_team(str(row["away_team"]))
    raise ValueError("No se pudieron resolver slugs de equipo")


def _perspectives_in_scope(
    home_slug: str,
    away_slug: str,
    team_filter: list[str] | None,
) -> list[tuple[str, str]]:
    filter_set = set(team_filter) if team_filter else None
    return perspectives_for_match(home_slug, away_slug, filter_set)


def _pending_perspectives(
    catalog: Catalog,
    source_match_id: str,
    perspectives: list[tuple[str, str]],
) -> list[tuple[str, str]]:
    return [
        (team_slug, rival_slug)
        for team_slug, rival_slug in perspectives
        if not catalog.is_perspective_skippable(source_match_id, team_slug, rival_slug)
    ]


def _recorded_events_file(
    catalog: Catalog,
    settings: Settings,
    source_match_id: str,
    team_slug: str,
    rival_slug: str,
) -> Path | None:
    """Events file stored on the perspective row, whatever layout it uses."""
    row = catalog.get_perspective(source_match_id, team_slug, rival_slug)
    rel = str((row or {}).get("events_path") or "")
    if not rel:
        return None
    path = settings.data_dir / rel
    if not path.is_file():
        return None
    return path


def _available_perspective_sources(
    catalog: Catalog,
    settings: Settings,
    source_match_id: str,
    perspectives: list[tuple[str, str]],
) -> set[tuple[str, str]]:
    """Perspectives whose events file can be copied onto the canonical path."""
    sources: set[tuple[str, str]] = set()
    for team_slug, rival_slug in perspectives:
        recorded = _recorded_events_file(
            catalog, settings, source_match_id, team_slug, rival_slug
        )
        if recorded is not None and _placement_from_events_file(recorded) is not None:
            sources.add((team_slug, rival_slug))
    return sources


def _pending_needs_network_fetch(
    pending: list[tuple[str, str]],
    sources: set[tuple[str, str]],
) -> bool:
    for team_slug, rival_slug in pending:
        if (rival_slug, team_slug) in sources:
            continue
        return True
    return False


def _phase_already_recorded_elsewhere(
    catalog: Catalog,
    source_match_id: str,
    torneo_filter: str | None,
) -> bool:
    """True when this phase filter already learned the match belongs to another phase."""
    if not torneo_filter:
        return False
    row = catalog.get_match(source_match_id)
    if not row:
        return False
    recorded = row.get("placement_torneo")
    return bool(recorded) and recorded != torneo_filter


def match_capture_needs_fetch(
    catalog: Catalog,
    settings: Settings,
    source_match_id: str,
    *,
    season_slug: str | None = None,
    team_filter: list[str] | None = None,
) -> bool:
    """True when capture must open the match page (not fully skippable or copy-only)."""
    if is_match_fully_skippable(catalog, source_match_id, team_filter=team_filter):
        return False
    row = catalog.get_match(source_match_id)
    if not row:
        return True
    home_slug = row.get("home_team_slug") or slugify_team(str(row["home_team"]))
    away_slug = row.get("away_team_slug") or slugify_team(str(row["away_team"]))
    in_scope = _perspectives_in_scope(str(home_slug), str(away_slug), team_filter)
    pending = _pending_perspectives(catalog, source_match_id, in_scope)
    if not pending:
        return False
    resolved_season = season_slug or catalog.get_tournament_slug_for_match(source_match_id)
    if not resolved_season:
        return True
    sources = _available_perspective_sources(
        catalog,
        settings,
        source_match_id,
        in_scope,
    )
    return _pending_needs_network_fetch(pending, sources)


def _sort_pending_materialization(
    pending: list[tuple[str, str]],
    sources: set[tuple[str, str]],
) -> list[tuple[str, str]]:
    copies = [
        (team_slug, rival_slug)
        for team_slug, rival_slug in pending
        if (rival_slug, team_slug) in sources
    ]
    writes = [
        (team_slug, rival_slug)
        for team_slug, rival_slug in pending
        if (rival_slug, team_slug) not in sources
    ]
    return copies + writes


def _events_document(path: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict):
        return None
    return doc


def _placement_from_events_file(path: Path) -> MatchPlacement | None:
    """Return placement when a complete events JSON has anio, torneo, and jornada.

    A partial document is not a copy source: the next capture must fetch again.
    """
    doc = _events_document(path)
    if doc is None or doc.get("coverage") != Coverage.COMPLETE.value:
        return None
    anio = doc.get("anio")
    torneo = doc.get("torneo")
    jornada = doc.get("jornada")
    if not anio or not torneo or not jornada:
        return None
    return MatchPlacement(str(anio), str(torneo), str(jornada))


def _recorded_coverage(
    path: Path,
    fallback: Coverage,
    fallback_reason: str | None,
) -> tuple[Coverage, str | None]:
    """Keep catalog coverage aligned with the events document."""
    doc = _events_document(path)
    if doc is None:
        return fallback, fallback_reason
    raw = doc.get("coverage")
    if raw == Coverage.PARTIAL.value:
        reason = doc.get("coverage_reason")
        return Coverage.PARTIAL, str(reason) if reason else fallback_reason
    if raw == Coverage.COMPLETE.value:
        return Coverage.COMPLETE, None
    return fallback, fallback_reason


def _metadata_from_mirror_perspective(
    catalog: Catalog,
    source_match_id: str,
    mirror_team: str,
    mirror_rival: str,
    *,
    raw_sha: str,
    event_count: int,
) -> tuple[str, int]:
    mirror_row = catalog.get_perspective(source_match_id, mirror_team, mirror_rival)
    if mirror_row:
        return (
            str(mirror_row.get("raw_sha256") or raw_sha),
            int(mirror_row.get("event_count") or event_count),
        )
    return raw_sha, event_count


def _materialize_perspectives(
    catalog: Catalog,
    settings: Settings,
    logger: RunLogger,
    *,
    source_match_id: str,
    season_slug: str,
    match_url: str,
    kickoff_date: str,
    pending: list[tuple[str, str]],
    in_scope: list[tuple[str, str]],
    payload: dict[str, Any] | None,
    raw_sha: str,
    raw_events: list[Any],
    quality_flags: list[str],
    coverage: Coverage,
    coverage_reason: str | None,
    score_home: int | None = None,
    score_away: int | None = None,
    torneo_filter: str | None = None,
) -> tuple[int, str | None, str | None, list[tuple[str, str]], list[tuple[str, str]]]:
    sources = _available_perspective_sources(
        catalog,
        settings,
        source_match_id,
        in_scope,
    )
    written = 0
    first_events_path: str | None = None
    first_raw_path: str | None = None
    failures: list[tuple[str, str]] = []
    succeeded: list[tuple[str, str]] = []

    for team_slug, rival_slug in _sort_pending_materialization(pending, sources):
        mirror_team, mirror_rival = rival_slug, team_slug
        used_copy = False
        perspective_event_count = len(raw_events)
        events_abs = None

        if (mirror_team, mirror_rival) in sources:
            try:
                source_events = _recorded_events_file(
                    catalog,
                    settings,
                    source_match_id,
                    mirror_team,
                    mirror_rival,
                )
                mirror_placement = (
                    _placement_from_events_file(source_events)
                    if source_events is not None
                    else None
                )
                if source_events is None or mirror_placement is None:
                    raise FileNotFoundError(
                        f"Falta events fuente {mirror_team}/{mirror_rival} "
                        f"para {source_match_id}"
                    )
                if torneo_filter is not None and mirror_placement.torneo != torneo_filter:
                    raise _TorneoFiltered(mirror_placement.torneo)
                events_abs = copy_perspective_events(
                    settings,
                    anio=mirror_placement.anio,
                    torneo=mirror_placement.torneo,
                    jornada=mirror_placement.jornada,
                    source_match_id=source_match_id,
                    from_team=mirror_team,
                    from_rival=mirror_rival,
                    to_team=team_slug,
                    to_rival=rival_slug,
                    source_events=source_events,
                    allow_overwrite=False,
                )
                used_copy = True
                _, perspective_event_count = _metadata_from_mirror_perspective(
                    catalog,
                    source_match_id,
                    mirror_team,
                    mirror_rival,
                    raw_sha=raw_sha,
                    event_count=len(raw_events),
                )
            except CompleteFileExistsError as exc:
                logger.info(
                    f"SKIP {source_match_id} {team_slug}/{rival_slug} ({exc})",
                    phase="skip",
                    source_match_id=source_match_id,
                )
                _progress(
                    f"SKIP {source_match_id} {team_slug}/{rival_slug}: {exc}"
                )
                if catalog.is_perspective_skippable(
                    source_match_id, team_slug, rival_slug
                ):
                    sources.add((team_slug, rival_slug))
                continue
            except (
                FileNotFoundError,
                json.JSONDecodeError,
                KeyError,
                TypeError,
                ValueError,
            ) as exc:
                if payload is None:
                    failures.append((team_slug, rival_slug))
                    logger.error(
                        f"FAIL {source_match_id} {team_slug}/{rival_slug}: {exc}",
                        phase="store",
                        source_match_id=source_match_id,
                    )
                    continue
        if events_abs is None and payload is not None:
            match_info = payload["matchInfo"]
            try:
                placement = placement_from_match_info(match_info)
            except StageClassificationError as exc:
                failures.append((team_slug, rival_slug))
                logger.error(
                    f"FAIL {source_match_id} {team_slug}/{rival_slug}: {exc}",
                    phase="store",
                    source_match_id=source_match_id,
                )
                continue
            if torneo_filter is not None and placement.torneo != torneo_filter:
                raise _TorneoFiltered(placement.torneo)
            stage = match_info.get("stage") or {}
            stage_name = str(stage.get("name") or "")
            week_raw = match_info.get("week")
            week = None if week_raw is None else str(week_raw)
            delivery = build_delivery_document(
                payload,
                match_url=match_url,
                season_slug=season_slug,
                kickoff_date=kickoff_date,
                source_match_id=source_match_id,
                placement=placement,
                stage_name=stage_name,
                week=week,
                coverage=coverage.value,
                coverage_reason=coverage_reason,
                score_home=score_home,
                score_away=score_away,
            )
            delivery["quality_flags"] = quality_flags
            delivery["storage_perspective"] = {
                "team_slug": team_slug,
                "rival_slug": rival_slug,
            }
            try:
                events_abs = write_perspective_events(
                    settings,
                    anio=placement.anio,
                    torneo=placement.torneo,
                    team_slug=team_slug,
                    rival_slug=rival_slug,
                    jornada=placement.jornada,
                    source_match_id=source_match_id,
                    delivery_document=delivery,
                    allow_overwrite=False,
                )
            except CompleteFileExistsError as exc:
                logger.info(
                    f"SKIP {source_match_id} {team_slug}/{rival_slug} ({exc})",
                    phase="skip",
                    source_match_id=source_match_id,
                )
                _progress(
                    f"SKIP {source_match_id} {team_slug}/{rival_slug}: {exc}"
                )
                if catalog.is_perspective_skippable(
                    source_match_id, team_slug, rival_slug
                ):
                    sources.add((team_slug, rival_slug))
                continue
        elif events_abs is None:
            failures.append((team_slug, rival_slug))
            continue

        if events_abs is None or not events_abs.is_file():
            failures.append((team_slug, rival_slug))
            continue

        events_relpath = settings_relative(settings, events_abs).as_posix()
        patch_delivery_official_scores(events_abs, score_home, score_away)
        recorded_coverage, recorded_reason = _recorded_coverage(
            events_abs, coverage, coverage_reason
        )

        catalog.upsert_perspective_stub(
            source_match_id=source_match_id,
            team_slug=team_slug,
            rival_slug=rival_slug,
        )
        catalog.record_perspective_success(
            source_match_id=source_match_id,
            team_slug=team_slug,
            rival_slug=rival_slug,
            coverage=recorded_coverage,
            events_path=events_relpath,
            event_count=perspective_event_count,
            quality_flags=quality_flags,
            coverage_reason=recorded_reason,
        )
        written += 1
        succeeded.append((team_slug, rival_slug))
        sources.add((team_slug, rival_slug))
        if first_events_path is None:
            first_events_path = events_relpath

        action = "COPY" if used_copy else "OK"
        logger.info(
            f"{action} {source_match_id} {team_slug}/{rival_slug} "
            f"({perspective_event_count} eventos)",
            phase="store",
            source_match_id=source_match_id,
        )
        _progress(
            f"{action} {source_match_id} {team_slug}/{rival_slug}: "
            f"{perspective_event_count} eventos"
        )

    return written, first_events_path, first_raw_path, failures, succeeded


def is_match_fully_skippable(
    catalog: Catalog,
    source_match_id: str,
    *,
    team_filter: list[str] | None = None,
) -> bool:
    row = catalog.get_match(source_match_id)
    if not row:
        return False
    home_slug = row.get("home_team_slug") or slugify_team(str(row["home_team"]))
    away_slug = row.get("away_team_slug") or slugify_team(str(row["away_team"]))
    perspectives = _perspectives_in_scope(
        str(home_slug), str(away_slug), team_filter
    )
    if not perspectives:
        return True
    return all(
        catalog.is_perspective_skippable(source_match_id, team_slug, rival_slug)
        for team_slug, rival_slug in perspectives
    )


def process_pending_matches(
    catalog: Catalog,
    settings: Settings,
    logger: RunLogger,
    *,
    season_filter: str | None = None,
    team_filter: list[str] | None = None,
    torneo_filter: str | None = None,
    abort_event: threading.Event | None = None,
) -> BatchProcessResult:
    """Capture all finished matches that are not skippable, using a worker pool."""
    effective_team_filter = team_filter if team_filter is not None else settings.team_filter
    pending = catalog.list_pending_finished(
        season_filter=season_filter,
        team_filter=effective_team_filter,
        torneo_filter=torneo_filter,
    )
    result = BatchProcessResult()
    result.counters.matches_seen = catalog.match_count()
    result.counters.skipped_complete = count_skippable_finished(
        catalog,
        season_filter=season_filter,
        team_filter=effective_team_filter,
    )

    if not pending:
        return result

    limiter = _RateLimiter(settings.delay)
    workers = max(1, min(12, settings.workers))
    abort = abort_event or threading.Event()

    def _work(row: dict[str, Any]) -> ProcessResult:
        if abort.is_set():
            return ProcessResult(
                outcome=ProcessOutcome.SKIP,
                source_match_id=row.get("source_match_id"),
                message="Abortado",
            )
        match_id = row["source_match_id"]
        if is_match_fully_skippable(
            catalog, match_id, team_filter=effective_team_filter
        ):
            in_scope = _in_scope_for_match(
                catalog, match_id, team_filter=effective_team_filter
            )
            paths = _format_perspective_paths(in_scope)
            stats = _perspective_stats_for_fully_skipped_match(
                catalog, match_id, team_filter=effective_team_filter
            )
            _progress(f"SKIP {match_id} {paths}: Partido ya extraído")
            return ProcessResult(
                outcome=ProcessOutcome.SKIP,
                source_match_id=match_id,
                coverage=Coverage.COMPLETE,
                message="Partido ya extraído",
                perspective_stats=stats,
            )
        match_url = row.get("match_url")
        if not match_url:
            return ProcessResult(
                outcome=ProcessOutcome.FAIL,
                source_match_id=match_id,
                coverage=Coverage.MISSING,
                message="Sin URL de ficha",
            )
        if match_capture_needs_fetch(
            catalog,
            settings,
            match_id,
            season_slug=row.get("season_slug"),
            team_filter=effective_team_filter,
        ):
            work_in_scope = _in_scope_for_match(
                catalog, match_id, team_filter=effective_team_filter
            )
            work_pending = _pending_perspectives(catalog, match_id, work_in_scope)
            paths = _format_perspective_paths(work_pending)
            _progress(f"FETCH {match_url} {paths}")
            limiter.wait()
        if abort.is_set():
            return ProcessResult(
                outcome=ProcessOutcome.SKIP,
                source_match_id=match_id,
                message="Abortado",
            )
        return process_one_match(
            catalog,
            settings,
            logger,
            match_url=match_url,
            season_slug=row.get("season_slug"),
            kickoff_date=row.get("kickoff_date"),
            source_match_id=match_id,
            score_home=row.get("score_home"),
            score_away=row.get("score_away"),
            team_filter=effective_team_filter,
            torneo_filter=torneo_filter,
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_work, row): row for row in pending}
        for future in as_completed(futures):
            if abort.is_set():
                result.aborted = True
                for pending_future in futures:
                    pending_future.cancel()
                break
            row = futures[future]
            match_id = row["source_match_id"]
            try:
                proc = future.result()
            except Exception as exc:  # noqa: BLE001 — worker may raise any failure
                proc = ProcessResult(
                    outcome=ProcessOutcome.FAIL,
                    source_match_id=match_id,
                    coverage=Coverage.MISSING,
                    message=str(exc),
                )

            if proc.outcome == ProcessOutcome.SKIP:
                if proc.message != "Abortado":
                    logger.info(
                        f"SKIP {proc.source_match_id}: {proc.message}",
                        phase="skip",
                        source_match_id=proc.source_match_id,
                    )
            elif proc.outcome == ProcessOutcome.OK:
                result.counters.attempted += 1
                if proc.coverage == Coverage.PARTIAL:
                    result.counters.partial += 1
                else:
                    result.counters.completed += 1
            else:
                result.counters.attempted += 1
                if proc.coverage == Coverage.PARTIAL:
                    result.counters.partial += 1
                else:
                    result.counters.missing += 1
                if proc.source_match_id and proc.message:
                    result.errors.append((proc.source_match_id, proc.message))

            _merge_perspective_stats(result.counters, proc.perspective_stats)

    return result


def count_skippable_finished(
    catalog: Catalog,
    *,
    season_filter: str | None = None,
    team_filter: list[str] | None = None,
) -> int:
    """Count finished matches fully skippable for the active team filter."""
    return sum(
        1
        for match_id in catalog.list_finished_match_ids(season_filter=season_filter)
        if is_match_fully_skippable(catalog, match_id, team_filter=team_filter)
    )


def process_one_match(
    catalog: Catalog,
    settings: Settings,
    logger: RunLogger,
    *,
    match_url: str,
    season_slug: str | None = None,
    kickoff_date: str | None = None,
    source_match_id: str | None = None,
    payload_override: dict[str, Any] | None = None,
    score_home: int | None = None,
    score_away: int | None = None,
    team_filter: list[str] | None = None,
    torneo_filter: str | None = None,
) -> ProcessResult:
    """Capture (or use override), normalize, persist per perspective, update catalog."""
    effective_filter = team_filter if team_filter is not None else settings.team_filter
    provisional_id = source_match_id
    early_home_slug = ""
    early_away_slug = ""
    early_in_scope: list[tuple[str, str]] = []
    early_pending: list[tuple[str, str]] = []
    early_season = season_slug

    if provisional_id:
        try:
            early_home_slug, early_away_slug = _slugs_for_match(catalog, provisional_id)
        except ValueError:
            early_home_slug, early_away_slug = "", ""
        if early_home_slug and early_away_slug:
            early_in_scope = _perspectives_in_scope(
                early_home_slug, early_away_slug, effective_filter
            )
            early_pending = _pending_perspectives(
                catalog, provisional_id, early_in_scope
            )
            if early_in_scope and not early_pending:
                paths = _format_perspective_paths(early_in_scope)
                skipped = _skipped_perspectives_in_scope(
                    catalog, provisional_id, early_in_scope
                )
                stats = _build_perspective_stats(
                    early_in_scope,
                    skipped_complete=skipped,
                    succeeded=[],
                    failed=[],
                )
                logger.info(
                    f"SKIP {provisional_id} {paths} (perspectivas complete en disco)",
                    phase="skip",
                    source_match_id=provisional_id,
                )
                _progress(f"SKIP {provisional_id} {paths}: Partido ya extraído")
                return ProcessResult(
                    outcome=ProcessOutcome.SKIP,
                    source_match_id=provisional_id,
                    coverage=Coverage.COMPLETE,
                    message="Partido ya extraído",
                    perspective_stats=stats,
                )
        early_season = early_season or catalog.get_tournament_slug_for_match(
            provisional_id
        )

    if provisional_id and _phase_already_recorded_elsewhere(
        catalog, provisional_id, torneo_filter
    ):
        logger.info(
            f"SKIP {provisional_id} (fase distinta de {torneo_filter})",
            phase="skip",
            source_match_id=provisional_id,
        )
        return ProcessResult(
            outcome=ProcessOutcome.SKIP,
            source_match_id=provisional_id,
            message="Partido fuera del filtro de torneo",
        )

    payload: dict[str, Any] | None = payload_override
    needs_fetch = payload_override is None
    if needs_fetch and provisional_id and early_pending and early_season:
        sources = _available_perspective_sources(
            catalog,
            settings,
            provisional_id,
            early_in_scope,
        )
        needs_fetch = _pending_needs_network_fetch(early_pending, sources)

    if not needs_fetch and payload is None and provisional_id and early_pending:
        row = catalog.get_match(provisional_id)
        if not row or not early_season:
            return ProcessResult(
                outcome=ProcessOutcome.FAIL,
                source_match_id=provisional_id,
                coverage=Coverage.MISSING,
                message="No se pudo resolver temporada para copia de perspectiva",
            )
        mirror_team, mirror_rival = early_pending[0][1], early_pending[0][0]
        mirror_row = catalog.get_perspective(
            provisional_id, mirror_team, mirror_rival
        )
        raw_sha = str((mirror_row or {}).get("raw_sha256") or "")
        event_count = int((mirror_row or {}).get("event_count") or 0)
        quality_flags_raw = (mirror_row or {}).get("quality_flags") or "[]"
        if isinstance(quality_flags_raw, str):
            quality_flags = json.loads(quality_flags_raw)
        else:
            quality_flags = list(quality_flags_raw or [])

        try:
            written, first_events_path, _first_raw_path, failures, succeeded = (
                _materialize_perspectives(
                catalog,
                settings,
                logger,
                source_match_id=provisional_id,
                season_slug=early_season,
                match_url=str(row.get("match_url") or match_url),
                kickoff_date=str(row.get("kickoff_date") or kickoff_date or "1970-01-01"),
                pending=early_pending,
                in_scope=early_in_scope,
                payload=None,
                raw_sha=raw_sha,
                raw_events=[None] * event_count,
                quality_flags=quality_flags,
                coverage=Coverage.COMPLETE,
                coverage_reason=None,
                score_home=_optional_int(row.get("score_home")),
                score_away=_optional_int(row.get("score_away")),
                torneo_filter=torneo_filter,
                )
            )
        except _TorneoFiltered as exc:
            catalog.record_classified_torneo(provisional_id, exc.torneo)
            return ProcessResult(
                outcome=ProcessOutcome.SKIP,
                source_match_id=provisional_id,
                message="Partido fuera del filtro de torneo",
            )
        skipped_at_start = _skipped_perspectives_in_scope(
            catalog, provisional_id, early_in_scope
        )
        copy_stats = _build_perspective_stats(
            early_in_scope,
            skipped_complete=skipped_at_start,
            succeeded=succeeded,
            failed=failures,
        )
        if failures:
            team_slug, rival_slug = failures[0]
            _progress(
                f"FAIL {provisional_id} {team_slug}/{rival_slug}: "
                f"Fallo al copiar perspectiva"
            )
            return ProcessResult(
                outcome=ProcessOutcome.FAIL,
                source_match_id=provisional_id,
                coverage=Coverage.MISSING,
                message=f"Fallo al copiar perspectiva {team_slug}/{rival_slug}",
                perspective_stats=copy_stats,
            )
        if written == 0:
            return ProcessResult(
                outcome=ProcessOutcome.SKIP,
                source_match_id=provisional_id,
                coverage=Coverage.COMPLETE,
                message="Todas las perspectivas ya existían",
                perspective_stats=copy_stats,
            )
        copied_coverage = Coverage.COMPLETE
        copied_reason = None
        if first_events_path:
            copied_coverage, copied_reason = _recorded_coverage(
                settings.data_dir / first_events_path,
                Coverage.COMPLETE,
                None,
            )
        if first_events_path and (
            copied_coverage == Coverage.PARTIAL
            or is_match_fully_skippable(
                catalog, provisional_id, team_filter=effective_filter
            )
        ):
            catalog.record_capture_success(
                source_match_id=provisional_id,
                coverage=copied_coverage,
                events_path=first_events_path,
                event_count=event_count,
                quality_flags=quality_flags,
                coverage_reason=copied_reason,
            )
        return ProcessResult(
            outcome=ProcessOutcome.OK,
            source_match_id=provisional_id,
            coverage=copied_coverage,
            message=f"{written} perspectiva(s) copiada(s)",
            event_count=event_count,
            perspective_stats=copy_stats,
        )

    if needs_fetch:
        fetch_pending = early_pending
        if fetch_pending:
            paths = _format_perspective_paths(fetch_pending)
            logger.info(f"FETCH {match_url} {paths}", phase="capture")
            _progress(f"FETCH {match_url} {paths}")
        else:
            logger.info(f"FETCH {match_url}", phase="capture")
            _progress(f"FETCH {match_url}")
        try:
            payload = capture_matchevent_payload(match_url)
        except MatcheventNotFoundError as exc:
            return _record_failure(
                catalog,
                logger,
                match_url=match_url,
                source_match_id=provisional_id,
                coverage=Coverage.MISSING,
                reason=str(exc),
                error=str(exc),
                team_filter=effective_filter,
            )
        except MatcheventCaptureError as exc:
            return _record_failure(
                catalog,
                logger,
                match_url=match_url,
                source_match_id=provisional_id,
                coverage=Coverage.MISSING,
                reason="Error al abrir la ficha de Scoresway",
                error=str(exc),
                team_filter=effective_filter,
            )

    assert payload is not None

    try:
        meta = metadata_from_payload(
            payload,
            match_url=match_url,
            season_slug=season_slug,
            source_match_id=source_match_id,
            kickoff_date=kickoff_date,
        )
    except ValueError as exc:
        return _record_failure(
            catalog,
            logger,
            match_url=match_url,
            source_match_id=provisional_id,
            coverage=Coverage.MISSING,
            reason="No se pudo identificar el partido",
            error=str(exc),
            payload=payload,
            team_filter=effective_filter,
        )

    resolved_id = meta["source_match_id"]
    resolved_season = meta["season_slug"]
    resolved_date = meta["kickoff_date"]
    home_slug, away_slug = _slugs_from_payload(payload)

    in_scope = _perspectives_in_scope(home_slug, away_slug, effective_filter)
    if not in_scope:
        return ProcessResult(
            outcome=ProcessOutcome.SKIP,
            source_match_id=resolved_id,
            coverage=Coverage.COMPLETE,
            message="Partido fuera del filtro de equipo",
        )

    pending = _pending_perspectives(catalog, resolved_id, in_scope)
    skipped_at_start = _skipped_perspectives_in_scope(catalog, resolved_id, in_scope)
    if not pending:
        paths = _format_perspective_paths(in_scope)
        stats = _build_perspective_stats(
            in_scope,
            skipped_complete=skipped_at_start,
            succeeded=[],
            failed=[],
        )
        logger.info(
            f"SKIP {resolved_id} {paths} (perspectivas complete en disco)",
            phase="skip",
            source_match_id=resolved_id,
        )
        _progress(f"SKIP {resolved_id} {paths}: Partido ya extraído")
        return ProcessResult(
            outcome=ProcessOutcome.SKIP,
            source_match_id=resolved_id,
            coverage=Coverage.COMPLETE,
            message="Partido ya extraído",
            perspective_stats=stats,
        )

    raw_events = extract_raw_events(payload)
    coverage = Coverage.COMPLETE if raw_events else Coverage.PARTIAL
    coverage_reason = None if raw_events else "Feed matchevent sin eventos"

    quality_flags = compute_quality_flags(
        payload,
        score_home=score_home,
        score_away=score_away,
    )
    raw_sha = sha256_json(payload)

    _upsert_catalog_from_payload(
        catalog,
        payload,
        match_url=match_url,
        source_match_id=resolved_id,
        season_slug=resolved_season,
        kickoff_date=resolved_date,
        home_slug=home_slug,
        away_slug=away_slug,
    )

    materialize_payload = payload if (needs_fetch or payload_override is not None) else None
    try:
        written, first_events_path, _first_raw_path, failures, succeeded = (
            _materialize_perspectives(
            catalog,
            settings,
            logger,
            source_match_id=resolved_id,
            season_slug=resolved_season,
            match_url=match_url,
            kickoff_date=resolved_date,
            pending=pending,
            in_scope=in_scope,
            payload=materialize_payload,
            raw_sha=raw_sha,
            raw_events=raw_events,
            quality_flags=quality_flags,
            coverage=coverage,
            coverage_reason=coverage_reason,
            score_home=score_home,
            score_away=score_away,
            torneo_filter=torneo_filter,
            )
        )
    except _TorneoFiltered as exc:
        catalog.record_classified_torneo(resolved_id, exc.torneo)
        return ProcessResult(
            outcome=ProcessOutcome.SKIP,
            source_match_id=resolved_id,
            message="Partido fuera del filtro de torneo",
        )
    ok_stats = _build_perspective_stats(
        in_scope,
        skipped_complete=skipped_at_start,
        succeeded=succeeded,
        failed=failures,
    )
    if coverage == Coverage.PARTIAL:
        ok_stats.perspectives_partial += ok_stats.perspectives_complete
        ok_stats.perspectives_complete = 0

    if failures:
        team_slug, rival_slug = failures[0]
        _progress(
            f"FAIL {resolved_id} {team_slug}/{rival_slug}: "
            "No se materializaron todas las perspectivas"
        )
        return ProcessResult(
            outcome=ProcessOutcome.FAIL,
            source_match_id=resolved_id,
            coverage=Coverage.MISSING,
            message="No se materializaron todas las perspectivas",
            perspective_stats=ok_stats,
        )

    if written == 0:
        return ProcessResult(
            outcome=ProcessOutcome.SKIP,
            source_match_id=resolved_id,
            coverage=Coverage.COMPLETE,
            message="Todas las perspectivas ya existían",
            perspective_stats=ok_stats,
        )

    if first_events_path and (
        coverage == Coverage.PARTIAL
        or is_match_fully_skippable(
            catalog, resolved_id, team_filter=effective_filter
        )
    ):
        catalog.record_capture_success(
            source_match_id=resolved_id,
            coverage=coverage,
            events_path=first_events_path,
            event_count=len(raw_events),
            quality_flags=quality_flags,
            coverage_reason=coverage_reason,
        )

    return ProcessResult(
        outcome=ProcessOutcome.OK,
        source_match_id=resolved_id,
        coverage=coverage,
        message=f"{written} perspectiva(s) escrita(s)",
        event_count=len(raw_events),
        perspective_stats=ok_stats,
    )


def _upsert_catalog_from_payload(
    catalog: Catalog,
    payload: dict[str, Any],
    *,
    match_url: str,
    source_match_id: str,
    season_slug: str,
    kickoff_date: str,
    home_slug: str,
    away_slug: str,
) -> None:
    match_info = payload.get("matchInfo") or {}
    competition = match_info.get("competition") or {}
    home, away, _, _ = _contestants_from_payload(payload)
    # Deprecated columns kept for schema compatibility (fixture home/away anchor).
    venue_role = "home"
    opponent = away or "unknown"
    existing_match = catalog.get_match(source_match_id)
    tournament_id: str | None
    if existing_match:
        tournament_id = str(existing_match["source_tournament_id"])
    else:
        tournament_id = catalog.get_tournament_id_by_slug(season_slug)
    if not tournament_id:
        tournament_id = str(competition.get("id") or season_slug)
    tournament_id = catalog.ensure_tournament(
        source_tournament_id=tournament_id,
        slug=season_slug,
        display_name=str(competition.get("name") or season_slug),
        label_family="liga_profesional",
        source_url=None,
    )
    catalog.upsert_match_stub(
        source_match_id=source_match_id,
        source_tournament_id=tournament_id,
        kickoff_date=kickoff_date,
        home_team=home or "unknown",
        away_team=away or "unknown",
        home_team_slug=home_slug,
        away_team_slug=away_slug,
        venue_role=venue_role,
        opponent=opponent,
        match_url=match_url,
        match_status=MatchStatus.FINISHED,
    )


def _record_failure(
    catalog: Catalog,
    logger: RunLogger,
    *,
    match_url: str,
    source_match_id: str | None,
    coverage: Coverage,
    reason: str,
    error: str | None,
    season_slug: str | None = None,
    kickoff_date: str | None = None,
    payload: dict[str, Any] | None = None,
    team_filter: list[str] | None = None,
    perspectives: list[tuple[str, str]] | None = None,
) -> ProcessResult:
    resolved_id = source_match_id
    home_slug = ""
    away_slug = ""
    if payload and not resolved_id:
        try:
            meta = metadata_from_payload(
                payload,
                match_url=match_url,
                season_slug=season_slug,
                kickoff_date=kickoff_date,
            )
            resolved_id = meta["source_match_id"]
            season_slug = meta["season_slug"]
            kickoff_date = meta["kickoff_date"]
            home_slug, away_slug = _slugs_from_payload(payload)
        except ValueError:
            resolved_id = None
    elif payload:
        home_slug, away_slug = _slugs_from_payload(payload)

    if resolved_id:
        if payload:
            _upsert_catalog_from_payload(
                catalog,
                payload,
                match_url=match_url,
                source_match_id=resolved_id,
                season_slug=season_slug or "manual-run",
                kickoff_date=kickoff_date or "1970-01-01",
                home_slug=home_slug or slugify_team("unknown"),
                away_slug=away_slug or slugify_team("unknown"),
            )
        target_perspectives = perspectives
        if not target_perspectives and home_slug and away_slug:
            target_perspectives = _perspectives_in_scope(
                home_slug, away_slug, team_filter
            )
        if target_perspectives:
            for team_slug, rival_slug in target_perspectives:
                catalog.upsert_perspective_stub(
                    source_match_id=resolved_id,
                    team_slug=team_slug,
                    rival_slug=rival_slug,
                )
                catalog.record_perspective_failure(
                    source_match_id=resolved_id,
                    team_slug=team_slug,
                    rival_slug=rival_slug,
                    coverage=coverage,
                    coverage_reason=reason,
                    last_error=error or reason,
                )
        catalog.record_capture_failure(
            source_match_id=resolved_id,
            coverage=coverage,
            coverage_reason=reason,
            last_error=error or reason,
        )

    logger.error(
        f"FAIL {resolved_id or match_url}: {reason}",
        phase="capture",
        source_match_id=resolved_id,
        error_type=type(error).__name__ if error else "CaptureError",
    )
    in_scope = (
        _perspectives_in_scope(home_slug, away_slug, team_filter)
        if home_slug and away_slug
        else (perspectives or [])
    )
    skipped = (
        _skipped_perspectives_in_scope(catalog, resolved_id, in_scope)
        if resolved_id and in_scope
        else []
    )
    failed = perspectives or (
        [
            (team_slug, rival_slug)
            for team_slug, rival_slug in in_scope
            if (team_slug, rival_slug) not in skipped
        ]
        if in_scope
        else []
    )
    if failed:
        for team_slug, rival_slug in failed:
            _progress(f"FAIL {resolved_id or match_url} {team_slug}/{rival_slug}: {reason}")
    else:
        _progress(f"FAIL {resolved_id or match_url}: {reason}")
    stats = _build_perspective_stats(
        in_scope,
        skipped_complete=skipped,
        succeeded=[],
        failed=failed,
        failed_coverage=coverage,
    )
    return ProcessResult(
        outcome=ProcessOutcome.FAIL,
        source_match_id=resolved_id,
        coverage=coverage,
        message=reason,
        perspective_stats=stats,
    )
