"""SQLite catalog: tournaments, matches, runs."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from typing import Any, TypeVar

from lpf.scraping.catalog.models import Coverage, MatchStatus, RunCounters, RunRecord, RunStatus
from lpf.scraping.logutil import RunLogger
from lpf.scraping.settings import Settings, ensure_data_root

_F = TypeVar("_F", bound=Callable[..., Any])


def _locked_db(method: _F) -> _F:
    """Serialize SQLite access for use from the capture worker pool."""

    @wraps(method)
    def wrapper(self: Catalog, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper  # type: ignore[return-value]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tournaments (
    source_tournament_id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    label_family TEXT NOT NULL,
    source_url TEXT,
    discovered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
    source_match_id TEXT PRIMARY KEY,
    source_tournament_id TEXT NOT NULL,
    kickoff_date TEXT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    venue_role TEXT NOT NULL,
    opponent TEXT NOT NULL,
    match_status TEXT NOT NULL,
    score_home INTEGER,
    score_away INTEGER,
    match_url TEXT,
    coverage TEXT NOT NULL DEFAULT 'absent',
    coverage_reason TEXT,
    events_path TEXT,
    raw_path TEXT,
    raw_sha256 TEXT,
    event_count INTEGER,
    extracted_at TEXT,
    last_error TEXT,
    quality_flags TEXT,
    FOREIGN KEY (source_tournament_id) REFERENCES tournaments(source_tournament_id)
);

CREATE INDEX IF NOT EXISTS idx_matches_tournament ON matches(source_tournament_id);
CREATE INDEX IF NOT EXISTS idx_matches_coverage ON matches(coverage);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    workers INTEGER NOT NULL,
    season_filter TEXT,
    team_filter TEXT,
    discovered_tournaments INTEGER DEFAULT 0,
    matches_seen INTEGER DEFAULT 0,
    skipped_complete INTEGER DEFAULT 0,
    attempted INTEGER DEFAULT 0,
    completed INTEGER DEFAULT 0,
    partial INTEGER DEFAULT 0,
    missing INTEGER DEFAULT 0,
    perspectives_seen INTEGER DEFAULT 0,
    perspectives_skipped_complete INTEGER DEFAULT 0,
    perspectives_attempted INTEGER DEFAULT 0,
    perspectives_complete INTEGER DEFAULT 0,
    perspectives_partial INTEGER DEFAULT 0,
    perspectives_missing INTEGER DEFAULT 0,
    report_path TEXT,
    log_path TEXT
);

CREATE TABLE IF NOT EXISTS match_perspectives (
    source_match_id TEXT NOT NULL,
    team_slug TEXT NOT NULL,
    rival_slug TEXT NOT NULL,
    coverage TEXT NOT NULL DEFAULT 'absent',
    coverage_reason TEXT,
    events_path TEXT,
    raw_path TEXT,
    raw_sha256 TEXT,
    event_count INTEGER,
    extracted_at TEXT,
    last_error TEXT,
    quality_flags TEXT,
    PRIMARY KEY (source_match_id, team_slug, rival_slug),
    FOREIGN KEY (source_match_id) REFERENCES matches(source_match_id)
);

CREATE INDEX IF NOT EXISTS idx_perspectives_match ON match_perspectives(source_match_id);
CREATE INDEX IF NOT EXISTS idx_perspectives_coverage ON match_perspectives(coverage);
"""

_SCHEMA_MIGRATIONS: list[tuple[str, str, str]] = [
    ("matches", "home_team_slug", "TEXT"),
    ("matches", "away_team_slug", "TEXT"),
    ("matches", "placement_torneo", "TEXT"),
    ("runs", "team_filter", "TEXT"),
    ("runs", "perspectives_seen", "INTEGER DEFAULT 0"),
    ("runs", "perspectives_skipped_complete", "INTEGER DEFAULT 0"),
    ("runs", "perspectives_attempted", "INTEGER DEFAULT 0"),
    ("runs", "perspectives_complete", "INTEGER DEFAULT 0"),
    ("runs", "perspectives_partial", "INTEGER DEFAULT 0"),
    ("runs", "perspectives_missing", "INTEGER DEFAULT 0"),
]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _new_run_id() -> str:
    stamp = _utc_now().strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


@dataclass
class ReconcileStats:
    imported_from_disk: int = 0
    gaps_opened: int = 0
    backfilled_perspectives: int = 0
    backfilled_scores: int = 0


def _is_legacy_relative_artifact_path(relpath: str | None) -> bool:
    if not relpath:
        return False
    parts = tuple(relpath.replace("\\", "/").split("/"))
    if len(parts) != 4 or parts[0] not in ("events", "raw"):
        return False
    from lpf.scraping.store.json_layout import is_legacy_date_layout

    return is_legacy_date_layout((parts[1], parts[2], parts[3]))


def _infer_legacy_perspective(row: dict[str, Any]) -> tuple[str, str] | None:
    """Map a legacy match row to a single (team_slug, rival_slug) perspective."""
    from lpf.scraping.domain.names import (
        is_rosario_central,
        slugify_team,
        venue_role_for_central,
    )

    home = str(row.get("home_team") or "")
    away = str(row.get("away_team") or "")
    home_slug = row.get("home_team_slug") or slugify_team(home)
    away_slug = row.get("away_team_slug") or slugify_team(away)
    if not home_slug or not away_slug:
        return None

    if is_rosario_central(home) or is_rosario_central(away):
        role = str(row.get("venue_role") or "")
        if role == "home" and is_rosario_central(home):
            return str(home_slug), str(away_slug)
        if role == "away" and is_rosario_central(away):
            return str(away_slug), str(home_slug)
        central_role = venue_role_for_central(home, away)
        if central_role == "home":
            return str(home_slug), str(away_slug)
        if central_role == "away":
            return str(away_slug), str(home_slug)

    return str(home_slug), str(away_slug)


def ensure_data_dirs(settings: Settings) -> None:
    """Create runtime directories under data_dir."""
    ensure_data_root(settings)


class Catalog:
    """SQLite-backed catalog for tournaments, matches, and runs."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        ensure_data_dirs(settings)
        self._conn = sqlite3.connect(
            settings.catalog_path,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._apply_migrations()
            self._conn.commit()

    def _apply_migrations(self) -> None:
        for table, column, col_type in _SCHEMA_MIGRATIONS:
            cols = {
                row[1]
                for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if column not in cols:
                self._conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"
                )

    @_locked_db
    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    @_locked_db
    def start_run(
        self,
        *,
        workers: int,
        season_filter: str | None = None,
        team_filter: list[str] | None = None,
    ) -> RunRecord:
        """Open a new run row and reserve log/report paths."""
        run_id = _new_run_id()
        started_at = _utc_now()
        log_path = str(settings_relative(self.settings, self.settings.logs_dir / f"{run_id}.jsonl"))
        report_path = str(
            settings_relative(self.settings, self.settings.reports_dir / f"{run_id}.md")
        )
        team_filter_value = ",".join(team_filter) if team_filter else None
        record = RunRecord(
            run_id=run_id,
            started_at=started_at,
            status=RunStatus.RUNNING,
            workers=workers,
            season_filter=season_filter,
            team_filter=team_filter_value,
            log_path=log_path,
            report_path=report_path,
        )
        self._conn.execute(
            """
            INSERT INTO runs (
                run_id, started_at, status, workers, season_filter, team_filter,
                report_path, log_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.run_id,
                _iso(record.started_at),
                record.status.value,
                record.workers,
                record.season_filter,
                team_filter_value,
                record.report_path,
                record.log_path,
            ),
        )
        self._conn.commit()
        return record

    @_locked_db
    def finish_run(
        self,
        run_id: str,
        status: RunStatus,
        counters: RunCounters | None = None,
    ) -> None:
        """Close a run with final status and optional counters."""
        counters = counters or RunCounters()
        self._conn.execute(
            """
            UPDATE runs SET
                finished_at = ?,
                status = ?,
                discovered_tournaments = ?,
                matches_seen = ?,
                skipped_complete = ?,
                attempted = ?,
                completed = ?,
                partial = ?,
                missing = ?,
                perspectives_seen = ?,
                perspectives_skipped_complete = ?,
                perspectives_attempted = ?,
                perspectives_complete = ?,
                perspectives_partial = ?,
                perspectives_missing = ?
            WHERE run_id = ?
            """,
            (
                _iso(_utc_now()),
                status.value,
                counters.discovered_tournaments,
                counters.matches_seen,
                counters.skipped_complete,
                counters.attempted,
                counters.completed,
                counters.partial,
                counters.missing,
                counters.perspectives_seen,
                counters.perspectives_skipped_complete,
                counters.perspectives_attempted,
                counters.perspectives_complete,
                counters.perspectives_partial,
                counters.perspectives_missing,
                run_id,
            ),
        )
        self._conn.commit()

    @_locked_db
    def get_last_run(self) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM runs ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    @_locked_db
    def coverage_counts(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT coverage, COUNT(*) AS n FROM matches GROUP BY coverage"
        ).fetchall()
        return {row["coverage"]: row["n"] for row in rows}

    @_locked_db
    def coverage_counts_by_tournament(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT t.slug, t.display_name, m.coverage, COUNT(*) AS n
            FROM matches m
            JOIN tournaments t ON t.source_tournament_id = m.source_tournament_id
            GROUP BY t.slug, t.display_name, m.coverage
            ORDER BY t.display_name, m.coverage
            """
        ).fetchall()
        return [dict(row) for row in rows]

    @_locked_db
    def perspective_coverage_counts(
        self,
        *,
        team_filter: list[str] | None = None,
    ) -> dict[str, int]:
        query = "SELECT coverage, COUNT(*) AS n FROM match_perspectives"
        params: list[Any] = []
        if team_filter:
            placeholders = ",".join("?" for _ in team_filter)
            query += f" WHERE team_slug IN ({placeholders})"
            params.extend(team_filter)
        query += " GROUP BY coverage"
        rows = self._conn.execute(query, params).fetchall()
        return {row["coverage"]: row["n"] for row in rows}

    @_locked_db
    def perspective_summary_for_team(self, team_slug: str) -> dict[str, int]:
        rows = self._conn.execute(
            """
            SELECT coverage, COUNT(*) AS n
            FROM match_perspectives
            WHERE team_slug = ?
            GROUP BY coverage
            """,
            (team_slug,),
        ).fetchall()
        return {row["coverage"]: row["n"] for row in rows}

    @_locked_db
    def tournament_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM tournaments").fetchone()
        return int(row["n"]) if row else 0

    @_locked_db
    def match_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM matches").fetchone()
        return int(row["n"]) if row else 0

    @_locked_db
    def get_match(self, source_match_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM matches WHERE source_match_id = ?",
            (source_match_id,),
        ).fetchone()
        return dict(row) if row else None

    def _artifact_paths_exist(self, events_path: str | None) -> bool:
        if not events_path:
            return False
        return (self.settings.data_dir / events_path).is_file()

    @_locked_db
    def record_classified_torneo(self, source_match_id: str, torneo: str) -> None:
        """Remember ``placement.torneo`` without marking the match complete.

        The events file was not written. Coverage stays absent so a later run
        with the matching phase, or with no phase filter, can still capture it.
        """
        self._conn.execute(
            """
            UPDATE matches
            SET placement_torneo = ?
            WHERE source_match_id = ?
            """,
            (torneo, source_match_id),
        )
        self._conn.commit()

    @_locked_db
    def is_skippable(self, source_match_id: str) -> bool:
        """True when catalog says complete and the events JSON exists on disk."""
        row = self.get_match(source_match_id)
        if not row or row.get("coverage") != Coverage.COMPLETE.value:
            return False
        return self._artifact_paths_exist(row.get("events_path"))

    @_locked_db
    def list_finished_match_ids(
        self,
        *,
        season_filter: str | None = None,
    ) -> list[str]:
        query = """
            SELECT m.source_match_id
            FROM matches m
            JOIN tournaments t ON t.source_tournament_id = m.source_tournament_id
            WHERE m.match_status = ?
        """
        params: list[Any] = [MatchStatus.FINISHED.value]
        if season_filter:
            query += " AND t.slug = ?"
            params.append(season_filter)
        rows = self._conn.execute(query, params).fetchall()
        return [row["source_match_id"] for row in rows]

    @_locked_db
    def list_pending_finished(
        self,
        *,
        season_filter: str | None = None,
        team_filter: list[str] | None = None,
        torneo_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Finished matches with at least one pending perspective in scope."""
        from lpf.scraping.capture.process import is_match_fully_skippable
        from lpf.scraping.domain.names import slugify_team
        from lpf.scraping.domain.perspectives import perspectives_for_match

        query = """
            SELECT m.*, t.slug AS season_slug
            FROM matches m
            JOIN tournaments t ON t.source_tournament_id = m.source_tournament_id
            WHERE m.match_status = ?
        """
        params: list[Any] = [MatchStatus.FINISHED.value]
        if season_filter:
            query += " AND t.slug = ?"
            params.append(season_filter)
        query += " ORDER BY m.kickoff_date, m.source_match_id"
        rows = self._conn.execute(query, params).fetchall()

        filter_set = set(team_filter) if team_filter else None
        pending_rows: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            match_id = data["source_match_id"]
            if is_match_fully_skippable(self, match_id, team_filter=team_filter):
                continue
            home_slug = data.get("home_team_slug") or slugify_team(str(data["home_team"]))
            away_slug = data.get("away_team_slug") or slugify_team(str(data["away_team"]))
            if not perspectives_for_match(str(home_slug), str(away_slug), filter_set):
                continue
            recorded_torneo = data.get("placement_torneo")
            if (
                torneo_filter
                and recorded_torneo
                and recorded_torneo != torneo_filter
            ):
                continue
            pending_rows.append(data)
        return pending_rows

    @_locked_db
    def reconcile_filesystem(self, logger: RunLogger | None = None) -> ReconcileStats:
        """
        Align catalog rows with on-disk JSON artifacts.

        - Orphan complete pair on disk → import as complete (legacy date or team/rival).
        - Catalog complete without both files → gap (missing).
        """
        from lpf.scraping.store.json_layout import (
            is_legacy_date_layout,
            is_perspective_layout,
            is_perspective_layout_without_date,
        )

        stats = ReconcileStats()
        events_root = self.settings.events_dir
        if events_root.is_dir():
            for events_path in events_root.rglob("*.events.json"):
                parts = events_path.relative_to(events_root).parts
                if is_legacy_date_layout(parts):
                    self._reconcile_legacy_events_file(
                        events_path,
                        parts,
                        stats,
                        logger,
                    )
                elif is_perspective_layout(parts) or is_perspective_layout_without_date(
                    parts
                ):
                    self._reconcile_perspective_events_file(
                        events_path,
                        parts,
                        stats,
                        logger,
                    )

        complete_rows = self._conn.execute(
            "SELECT * FROM matches WHERE coverage = ?",
            (Coverage.COMPLETE.value,),
        ).fetchall()
        for row in complete_rows:
            data = dict(row)
            if self._artifact_paths_exist(data.get("events_path")):
                continue
            self._conn.execute(
                """
                UPDATE matches SET
                    coverage = ?,
                    coverage_reason = ?,
                    last_error = ?
                WHERE source_match_id = ?
                """,
                (
                    Coverage.MISSING.value,
                    "Archivo JSON complete ausente en disco",
                    "Gap tras reconcile: faltan artefactos en disco",
                    data["source_match_id"],
                ),
            )
            self._conn.commit()
            stats.gaps_opened += 1
            if logger:
                logger.warning(
                    f"Reconcile gap {data['source_match_id']}: fila complete sin archivos",
                    phase="reconcile",
                    source_match_id=data["source_match_id"],
                )

        perspective_rows = self._conn.execute(
            "SELECT * FROM match_perspectives WHERE coverage = ?",
            (Coverage.COMPLETE.value,),
        ).fetchall()
        for row in perspective_rows:
            data = dict(row)
            if self._artifact_paths_exist(data.get("events_path")):
                continue
            self._conn.execute(
                """
                UPDATE match_perspectives SET
                    coverage = ?,
                    coverage_reason = ?,
                    last_error = ?
                WHERE source_match_id = ? AND team_slug = ? AND rival_slug = ?
                """,
                (
                    Coverage.MISSING.value,
                    "Archivo JSON complete ausente en disco",
                    "Gap tras reconcile: faltan artefactos en disco",
                    data["source_match_id"],
                    data["team_slug"],
                    data["rival_slug"],
                ),
            )
            self._conn.commit()
            stats.gaps_opened += 1
            if logger:
                logger.warning(
                    f"Reconcile gap {data['source_match_id']} "
                    f"{data['team_slug']}/{data['rival_slug']}: fila complete sin archivos",
                    phase="reconcile",
                    source_match_id=data["source_match_id"],
                )

        stats.backfilled_perspectives = self.backfill_legacy_match_perspectives(logger)
        from lpf.scraping.normalize.events import backfill_events_official_scores

        stats.backfilled_scores = backfill_events_official_scores(
            self.settings.events_dir,
            self.list_official_scores(),
        )
        return stats

    @_locked_db
    def backfill_legacy_match_perspectives(
        self,
        logger: RunLogger | None = None,
    ) -> int:
        """
        Create ``match_perspectives`` rows from legacy match-level ``events_path``.

        Legacy layout: ``events/{season}/{YYYY-MM-DD}/{id}.events.json``.
        """
        rows = self._conn.execute(
            """
            SELECT * FROM matches
            WHERE coverage = ? AND events_path IS NOT NULL
            """,
            (Coverage.COMPLETE.value,),
        ).fetchall()
        backfilled = 0
        for row in rows:
            data = dict(row)
            events_path = str(data.get("events_path") or "")
            if not _is_legacy_relative_artifact_path(events_path):
                continue
            if not self._artifact_paths_exist(events_path):
                continue

            inferred = _infer_legacy_perspective(data)
            if not inferred:
                continue
            team_slug, rival_slug = inferred
            match_id = str(data["source_match_id"])
            if self.is_perspective_skippable(match_id, team_slug, rival_slug):
                continue

            quality_flags: list[str] = []
            raw_flags = data.get("quality_flags")
            if raw_flags:
                try:
                    parsed = json.loads(raw_flags)
                    if isinstance(parsed, list):
                        quality_flags = parsed
                except json.JSONDecodeError:
                    quality_flags = []

            self.upsert_perspective_stub(
                source_match_id=match_id,
                team_slug=team_slug,
                rival_slug=rival_slug,
            )
            self.record_perspective_success(
                source_match_id=match_id,
                team_slug=team_slug,
                rival_slug=rival_slug,
                coverage=Coverage.COMPLETE,
                events_path=events_path,
                event_count=int(data.get("event_count") or 0),
                quality_flags=quality_flags,
            )
            backfilled += 1
            if logger:
                logger.debug(
                    f"Backfill perspectiva {match_id} {team_slug}/{rival_slug} "
                    "desde path legacy",
                    phase="reconcile",
                    source_match_id=match_id,
                )
        return backfilled

    def _reconcile_legacy_events_file(
        self,
        events_path: Path,
        parts: tuple[str, ...],
        stats: ReconcileStats,
        logger: RunLogger | None,
    ) -> None:
        from lpf.scraping.store.json_layout import legacy_date_relative_artifact_paths

        season_slug, kickoff_date, filename = parts[0], parts[1], parts[-1]
        source_match_id = filename.removesuffix(".events.json")
        events_relpath, raw_relpath = legacy_date_relative_artifact_paths(
            self.settings, season_slug, kickoff_date, source_match_id
        )
        if not self._artifact_paths_exist(events_relpath):
            return

        row = self.get_match(source_match_id)
        if row and self.is_skippable(source_match_id):
            return

        try:
            doc = json.loads(events_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        raw_sha = (doc.get("provenance") or {}).get("raw_sha256") or ""
        event_count = len(doc.get("events") or [])
        extracted_at = (doc.get("provenance") or {}).get("extracted_at") or _iso(
            _utc_now()
        )
        tournament_id = str(doc.get("source_tournament_id") or season_slug)
        home = str(doc.get("home_team") or "unknown")
        away = str(doc.get("away_team") or "unknown")
        venue_role = str(doc.get("venue_role") or "home")
        opponent = away if venue_role == "home" else home
        match_url = (doc.get("provenance") or {}).get("match_url")

        tournament_id = self.ensure_tournament(
            source_tournament_id=tournament_id,
            slug=season_slug,
            display_name=season_slug,
            label_family="liga_profesional",
            source_url=None,
        )
        self.upsert_match_stub(
            source_match_id=source_match_id,
            source_tournament_id=tournament_id,
            kickoff_date=kickoff_date,
            home_team=home,
            away_team=away,
            venue_role=venue_role,
            opponent=opponent,
            match_url=match_url,
            match_status=MatchStatus.FINISHED,
        )
        self._conn.execute(
            """
            UPDATE matches SET
                coverage = ?,
                coverage_reason = NULL,
                events_path = ?,
                raw_path = ?,
                raw_sha256 = ?,
                event_count = ?,
                extracted_at = ?,
                last_error = NULL
            WHERE source_match_id = ?
            """,
            (
                Coverage.COMPLETE.value,
                events_relpath,
                raw_relpath,
                raw_sha,
                event_count,
                extracted_at,
                source_match_id,
            ),
        )
        self._conn.commit()
        stats.imported_from_disk += 1
        if logger:
            logger.debug(
                f"Reconcile import {source_match_id} desde disco (legacy)",
                phase="reconcile",
                source_match_id=source_match_id,
            )

    def _reconcile_perspective_events_file(
        self,
        events_path: Path,
        parts: tuple[str, ...],
        stats: ReconcileStats,
        logger: RunLogger | None,
    ) -> None:
        from lpf.scraping.domain.names import slugify_team
        from lpf.scraping.store.json_layout import (
            is_perspective_layout,
            is_perspective_layout_without_date,
            relative_artifact_paths,
        )

        if is_perspective_layout(parts):
            season_slug, team_slug, rival_slug, kickoff_date, filename = (
                parts[0],
                parts[1],
                parts[2],
                parts[3],
                parts[-1],
            )
            use_canonical_paths = True
        elif is_perspective_layout_without_date(parts):
            season_slug, team_slug, rival_slug, filename = (
                parts[0],
                parts[1],
                parts[2],
                parts[-1],
            )
            kickoff_date = ""
            use_canonical_paths = False
        else:
            return

        source_match_id = filename.removesuffix(".events.json")

        try:
            doc = json.loads(events_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        kickoff_date = kickoff_date or str(doc.get("kickoff_date") or "1970-01-01")
        if use_canonical_paths:
            events_relpath, _raw_relpath = relative_artifact_paths(
                self.settings,
                season_slug,
                team_slug,
                rival_slug,
                kickoff_date,
                source_match_id,
            )
        else:
            events_relpath = settings_relative(self.settings, events_path).as_posix()
        if not self._artifact_paths_exist(events_relpath):
            return
        if self.is_perspective_skippable(source_match_id, team_slug, rival_slug):
            return

        event_count = len(doc.get("events") or [])
        tournament_id = str(doc.get("source_tournament_id") or season_slug)
        home = str(doc.get("home_team") or "unknown")
        away = str(doc.get("away_team") or "unknown")
        venue_role = str(doc.get("venue_role") or "home")
        opponent = away if venue_role == "home" else home
        match_url = (doc.get("provenance") or {}).get("match_url")
        home_team_slug = slugify_team(home)
        away_team_slug = slugify_team(away)
        quality_flags = doc.get("quality_flags") or []

        tournament_id = self.ensure_tournament(
            source_tournament_id=tournament_id,
            slug=season_slug,
            display_name=season_slug,
            label_family="liga_profesional",
            source_url=None,
        )
        self.upsert_match_stub(
            source_match_id=source_match_id,
            source_tournament_id=tournament_id,
            kickoff_date=kickoff_date,
            home_team=home,
            away_team=away,
            home_team_slug=home_team_slug,
            away_team_slug=away_team_slug,
            venue_role=venue_role,
            opponent=opponent,
            match_url=match_url,
            match_status=MatchStatus.FINISHED,
        )
        self.upsert_perspective_stub(
            source_match_id=source_match_id,
            team_slug=team_slug,
            rival_slug=rival_slug,
        )
        self.record_perspective_success(
            source_match_id=source_match_id,
            team_slug=team_slug,
            rival_slug=rival_slug,
            coverage=Coverage.COMPLETE,
            events_path=events_relpath,
            event_count=event_count,
            quality_flags=quality_flags if isinstance(quality_flags, list) else [],
        )
        stats.imported_from_disk += 1
        if logger:
            logger.debug(
                f"Reconcile import {source_match_id} {team_slug}/{rival_slug} desde disco",
                phase="reconcile",
                source_match_id=source_match_id,
            )

    @_locked_db
    def get_tournament_slug_for_match(self, source_match_id: str) -> str | None:
        row = self._conn.execute(
            """
            SELECT t.slug
            FROM matches m
            JOIN tournaments t ON t.source_tournament_id = m.source_tournament_id
            WHERE m.source_match_id = ?
            """,
            (source_match_id,),
        ).fetchone()
        return str(row["slug"]) if row else None

    @_locked_db
    def get_tournament_id_by_slug(self, slug: str) -> str | None:
        row = self._conn.execute(
            "SELECT source_tournament_id FROM tournaments WHERE slug = ?",
            (slug,),
        ).fetchone()
        return str(row["source_tournament_id"]) if row else None

    @_locked_db
    def ensure_tournament(
        self,
        *,
        source_tournament_id: str,
        slug: str,
        display_name: str,
        label_family: str,
        source_url: str | None = None,
    ) -> str:
        """
        Insert or refresh tournament metadata.

        ``slug`` is unique in the catalog (discover seeds it). When the matchevent
        feed reports a different ``competition.id``, keep the discover id so FK
        rows and URLs stay consistent.
        """
        existing_slug = self.get_tournament_id_by_slug(slug)
        if existing_slug:
            canonical_id = existing_slug
            self._conn.execute(
                """
                UPDATE tournaments SET
                    display_name = ?,
                    label_family = ?,
                    source_url = COALESCE(?, source_url)
                WHERE source_tournament_id = ?
                """,
                (display_name, label_family, source_url, canonical_id),
            )
            self._conn.commit()
            return canonical_id

        self._conn.execute(
            """
            INSERT INTO tournaments (
                source_tournament_id, slug, display_name, label_family,
                source_url, discovered_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_tournament_id) DO UPDATE SET
                slug = excluded.slug,
                display_name = excluded.display_name,
                label_family = excluded.label_family,
                source_url = COALESCE(excluded.source_url, tournaments.source_url)
            """,
            (
                source_tournament_id,
                slug,
                display_name,
                label_family,
                source_url,
                _iso(_utc_now()),
            ),
        )
        self._conn.commit()
        return source_tournament_id

    @_locked_db
    def get_perspective(
        self,
        source_match_id: str,
        team_slug: str,
        rival_slug: str,
    ) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT * FROM match_perspectives
            WHERE source_match_id = ? AND team_slug = ? AND rival_slug = ?
            """,
            (source_match_id, team_slug, rival_slug),
        ).fetchone()
        return dict(row) if row else None

    @_locked_db
    def upsert_perspective_stub(
        self,
        *,
        source_match_id: str,
        team_slug: str,
        rival_slug: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO match_perspectives (
                source_match_id, team_slug, rival_slug, coverage
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT(source_match_id, team_slug, rival_slug) DO NOTHING
            """,
            (source_match_id, team_slug, rival_slug, Coverage.ABSENT.value),
        )
        self._conn.commit()

    @_locked_db
    def is_perspective_skippable(
        self,
        source_match_id: str,
        team_slug: str,
        rival_slug: str,
    ) -> bool:
        row = self.get_perspective(source_match_id, team_slug, rival_slug)
        if not row or row.get("coverage") != Coverage.COMPLETE.value:
            return False
        return self._artifact_paths_exist(row.get("events_path"))

    @_locked_db
    def record_perspective_success(
        self,
        *,
        source_match_id: str,
        team_slug: str,
        rival_slug: str,
        coverage: Coverage,
        events_path: str,
        event_count: int,
        quality_flags: list[str] | None = None,
        coverage_reason: str | None = None,
    ) -> None:
        if coverage not in (Coverage.COMPLETE, Coverage.PARTIAL):
            raise ValueError(
                "record_perspective_success solo acepta coverage=complete o partial"
            )
        if not (self.settings.data_dir / events_path).is_file():
            raise FileNotFoundError(f"Falta events_path: {events_path}")

        flags_json = json.dumps(quality_flags or [], ensure_ascii=False)
        self._conn.execute(
            """
            INSERT INTO match_perspectives (
                source_match_id, team_slug, rival_slug, coverage,
                coverage_reason, events_path, raw_path, raw_sha256,
                event_count, extracted_at, last_error, quality_flags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
            ON CONFLICT(source_match_id, team_slug, rival_slug) DO UPDATE SET
                coverage = excluded.coverage,
                coverage_reason = excluded.coverage_reason,
                events_path = excluded.events_path,
                raw_path = excluded.raw_path,
                raw_sha256 = excluded.raw_sha256,
                event_count = excluded.event_count,
                extracted_at = excluded.extracted_at,
                last_error = NULL,
                quality_flags = excluded.quality_flags
            """,
            (
                source_match_id,
                team_slug,
                rival_slug,
                coverage.value,
                coverage_reason,
                events_path,
                None,
                None,
                event_count,
                _iso(_utc_now()),
                flags_json,
            ),
        )
        self._conn.commit()

    @_locked_db
    def record_perspective_failure(
        self,
        *,
        source_match_id: str,
        team_slug: str,
        rival_slug: str,
        coverage: Coverage,
        coverage_reason: str,
        last_error: str,
    ) -> None:
        if coverage == Coverage.COMPLETE:
            raise ValueError("No registrar failure con coverage=complete")

        self._conn.execute(
            """
            INSERT INTO match_perspectives (
                source_match_id, team_slug, rival_slug, coverage,
                coverage_reason, last_error, extracted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_match_id, team_slug, rival_slug) DO UPDATE SET
                coverage = excluded.coverage,
                coverage_reason = excluded.coverage_reason,
                last_error = excluded.last_error,
                extracted_at = excluded.extracted_at
            """,
            (
                source_match_id,
                team_slug,
                rival_slug,
                coverage.value,
                coverage_reason,
                last_error,
                _iso(_utc_now()),
            ),
        )
        self._conn.commit()

    @_locked_db
    def upsert_match_stub(
        self,
        *,
        source_match_id: str,
        source_tournament_id: str,
        kickoff_date: str,
        home_team: str,
        away_team: str,
        venue_role: str,
        opponent: str,
        match_url: str | None,
        match_status: MatchStatus,
        home_team_slug: str | None = None,
        away_team_slug: str | None = None,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO matches (
                source_match_id, source_tournament_id, kickoff_date,
                home_team, away_team, home_team_slug, away_team_slug,
                venue_role, opponent, match_status,
                match_url, coverage
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_match_id) DO UPDATE SET
                source_tournament_id = excluded.source_tournament_id,
                kickoff_date = excluded.kickoff_date,
                home_team = excluded.home_team,
                away_team = excluded.away_team,
                home_team_slug = COALESCE(excluded.home_team_slug, matches.home_team_slug),
                away_team_slug = COALESCE(excluded.away_team_slug, matches.away_team_slug),
                venue_role = excluded.venue_role,
                opponent = excluded.opponent,
                match_status = excluded.match_status,
                match_url = COALESCE(excluded.match_url, matches.match_url)
            """,
            (
                source_match_id,
                source_tournament_id,
                kickoff_date,
                home_team,
                away_team,
                home_team_slug,
                away_team_slug,
                venue_role,
                opponent,
                match_status.value,
                match_url,
                Coverage.ABSENT.value,
            ),
        )
        self._conn.commit()

    @_locked_db
    def update_quality_flags(
        self,
        source_match_id: str,
        quality_flags: list[str],
    ) -> None:
        self._conn.execute(
            "UPDATE matches SET quality_flags = ? WHERE source_match_id = ?",
            (json.dumps(quality_flags, ensure_ascii=False), source_match_id),
        )
        self._conn.commit()

    @_locked_db
    def record_capture_success(
        self,
        *,
        source_match_id: str,
        coverage: Coverage,
        events_path: str,
        event_count: int,
        quality_flags: list[str] | None = None,
        coverage_reason: str | None = None,
    ) -> None:
        if coverage not in (Coverage.COMPLETE, Coverage.PARTIAL):
            raise ValueError(
                "record_capture_success solo acepta coverage=complete o partial"
            )
        if not (self.settings.data_dir / events_path).is_file():
            raise FileNotFoundError(f"Falta events_path: {events_path}")

        flags_json = json.dumps(quality_flags or [], ensure_ascii=False)
        self._conn.execute(
            """
            UPDATE matches SET
                coverage = ?,
                coverage_reason = ?,
                events_path = ?,
                raw_path = ?,
                raw_sha256 = ?,
                event_count = ?,
                extracted_at = ?,
                last_error = NULL,
                quality_flags = ?
            WHERE source_match_id = ?
            """,
            (
                coverage.value,
                coverage_reason,
                events_path,
                None,
                None,
                event_count,
                _iso(_utc_now()),
                flags_json,
                source_match_id,
            ),
        )
        self._conn.commit()

    @_locked_db
    def list_official_scores(self) -> dict[str, tuple[int, int]]:
        """Return ``source_match_id → (home, away)`` for complete official scores."""
        rows = self._conn.execute(
            """
            SELECT source_match_id, score_home, score_away
            FROM matches
            WHERE score_home IS NOT NULL AND score_away IS NOT NULL
            """
        ).fetchall()
        return {
            str(row["source_match_id"]): (int(row["score_home"]), int(row["score_away"]))
            for row in rows
        }

    @_locked_db
    def update_match_scores(
        self,
        source_match_id: str,
        *,
        score_home: int | None,
        score_away: int | None,
    ) -> None:
        self._conn.execute(
            """
            UPDATE matches SET score_home = ?, score_away = ?
            WHERE source_match_id = ?
            """,
            (score_home, score_away, source_match_id),
        )
        self._conn.commit()

    @_locked_db
    def record_capture_failure(
        self,
        *,
        source_match_id: str,
        coverage: Coverage,
        coverage_reason: str,
        last_error: str,
    ) -> None:
        if coverage == Coverage.COMPLETE:
            raise ValueError("No registrar failure con coverage=complete")

        self._conn.execute(
            """
            UPDATE matches SET
                coverage = ?,
                coverage_reason = ?,
                last_error = ?,
                extracted_at = ?
            WHERE source_match_id = ?
            """,
            (
                coverage.value,
                coverage_reason,
                last_error,
                _iso(_utc_now()),
                source_match_id,
            ),
        )
        self._conn.commit()


def settings_relative(settings: Settings, path: Path) -> Path:
    """Return path relative to data_dir when possible."""
    try:
        return path.relative_to(settings.data_dir)
    except ValueError:
        return path


def open_catalog(settings: Settings) -> Catalog:
    return Catalog(settings)
