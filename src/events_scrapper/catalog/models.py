"""Catalog entity models."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pydantic import BaseModel, Field

from events_scrapper.domain.names import LabelFamily


class MatchStatus(StrEnum):
    SCHEDULED = "scheduled"
    LIVE = "live"
    FINISHED = "finished"
    POSTPONED = "postponed"
    ABANDONED = "abandoned"
    CANCELLED = "cancelled"


class Coverage(StrEnum):
    ABSENT = "absent"
    COMPLETE = "complete"
    PARTIAL = "partial"
    MISSING = "missing"


class RunStatus(StrEnum):
    RUNNING = "running"
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    ABORTED = "aborted"


class Tournament(BaseModel):
    source_tournament_id: str
    slug: str
    display_name: str
    label_family: LabelFamily
    source_url: str | None = None
    discovered_at: datetime


class Match(BaseModel):
    source_match_id: str
    source_tournament_id: str
    kickoff_date: str
    home_team: str
    away_team: str
    home_team_slug: str | None = None
    away_team_slug: str | None = None
    venue_role: str
    opponent: str
    match_status: MatchStatus
    score_home: int | None = None
    score_away: int | None = None
    match_url: str | None = None
    coverage: Coverage = Coverage.ABSENT
    coverage_reason: str | None = None
    events_path: str | None = None
    raw_path: str | None = None
    raw_sha256: str | None = None
    event_count: int | None = None
    extracted_at: datetime | None = None
    last_error: str | None = None
    quality_flags: list[str] = Field(default_factory=list)


class PerspectiveKey(BaseModel):
    source_match_id: str
    team_slug: str
    rival_slug: str


class MatchPerspective(BaseModel):
    source_match_id: str
    team_slug: str
    rival_slug: str
    coverage: Coverage = Coverage.ABSENT
    coverage_reason: str | None = None
    events_path: str | None = None
    raw_path: str | None = None
    raw_sha256: str | None = None
    event_count: int | None = None
    extracted_at: datetime | None = None
    last_error: str | None = None
    quality_flags: list[str] = Field(default_factory=list)


class RunRecord(BaseModel):
    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    status: RunStatus = RunStatus.RUNNING
    workers: int
    season_filter: str | None = None
    team_filter: str | None = None
    discovered_tournaments: int = 0
    matches_seen: int = 0
    skipped_complete: int = 0
    attempted: int = 0
    completed: int = 0
    partial: int = 0
    missing: int = 0
    report_path: str | None = None
    log_path: str | None = None


class RunCounters(BaseModel):
    """Mutable counters updated during a run."""

    discovered_tournaments: int = 0
    matches_seen: int = 0
    skipped_complete: int = 0
    attempted: int = 0
    completed: int = 0
    partial: int = 0
    missing: int = 0
    perspectives_seen: int = 0
    perspectives_skipped_complete: int = 0
    perspectives_attempted: int = 0
    perspectives_complete: int = 0
    perspectives_partial: int = 0
    perspectives_missing: int = 0

    def as_dict(self) -> dict[str, int]:
        return self.model_dump()
