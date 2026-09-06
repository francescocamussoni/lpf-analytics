"""Application settings and path resolution."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

_REPO_ROOT = Path(__file__).resolve().parents[2]


class CompetitionRules(BaseModel):
    """Allow/deny patterns loaded from config/competitions.yml."""

    allowlist: dict[str, Any] = Field(default_factory=dict)
    denylist: dict[str, Any] = Field(default_factory=dict)

    @property
    def label_families(self) -> list[str]:
        return list(self.allowlist.get("label_families", []))

    @property
    def allow_patterns(self) -> list[str]:
        return [str(p).lower() for p in self.allowlist.get("label_patterns", [])]

    @property
    def deny_patterns(self) -> list[str]:
        return [str(p).lower() for p in self.denylist.get("label_patterns", [])]


class Settings(BaseModel):
    """Runtime configuration for CLI commands."""

    data_dir: Path = Field(default=Path("data"))
    workers: int = Field(default=2, ge=1, le=4)
    delay: float = Field(default=2.0, ge=0.0)
    verbosity: int = Field(default=0, ge=0)
    quiet: bool = False
    season: str | None = None
    team_filter: list[str] | None = None
    competitions_path: Path = Field(default=_REPO_ROOT / "config" / "competitions.yml")

    model_config = {"arbitrary_types_allowed": True}

    @field_validator("data_dir", "competitions_path", mode="before")
    @classmethod
    def _to_path(cls, value: str | Path) -> Path:
        return Path(value)

    @property
    def catalog_path(self) -> Path:
        return self.data_dir / "catalog.sqlite"

    @property
    def events_dir(self) -> Path:
        return self.data_dir / "events"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    def log_level(self) -> int:
        if self.quiet:
            return logging.WARNING
        if self.verbosity >= 1:
            return logging.DEBUG
        return logging.INFO

    def load_competition_rules(self) -> CompetitionRules:
        if not self.competitions_path.is_file():
            raise FileNotFoundError(
                f"No se encontró competitions.yml en {self.competitions_path}"
            )
        with self.competitions_path.open(encoding="utf-8") as handle:
            raw = yaml.safe_load(handle) or {}
        return CompetitionRules.model_validate(raw)


@lru_cache
def default_competitions_path() -> Path:
    return _REPO_ROOT / "config" / "competitions.yml"


def build_settings(
    *,
    data_dir: Path = Path("data"),
    workers: int = 2,
    delay: float = 2.0,
    verbosity: int = 0,
    quiet: bool = False,
    season: str | None = None,
    team_filter: list[str] | None = None,
    competitions_path: Path | None = None,
) -> Settings:
    return Settings(
        data_dir=data_dir,
        workers=workers,
        delay=delay,
        verbosity=verbosity,
        quiet=quiet,
        season=season,
        team_filter=team_filter,
        competitions_path=competitions_path or default_competitions_path(),
    )
