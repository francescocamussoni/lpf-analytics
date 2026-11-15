"""Runtime settings for the scraping domain.

``data_dir`` is resolved through :func:`lpf.core.config.resolve_data_root`
(explicit argument > ``LPF_DATA_ROOT`` > ``./data``).  Derived layout paths
come from :mod:`lpf.core.paths`.

``competitions.yml`` is a packaged resource (``lpf.scraping.resources``).
Pass ``competitions_path`` to override it with a file on disk (research.md R5).
"""

from __future__ import annotations

import logging
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from lpf.core.config import DataRootOrigin, resolve_data_root
from lpf.core.paths import catalog_path as _catalog_path
from lpf.core.paths import events_dir as _events_dir
from lpf.core.paths import logs_dir as _logs_dir
from lpf.core.paths import raw_dir as _raw_dir
from lpf.core.paths import reports_dir as _reports_dir


class CompetitionRules(BaseModel):
    """Allow/deny patterns loaded from competitions.yml."""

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
    """Runtime configuration for scraping commands."""

    data_dir: Path = Field(default_factory=lambda: resolve_data_root().path)
    data_root_origin: DataRootOrigin = DataRootOrigin.default
    workers: int = Field(default=2, ge=1, le=12)
    delay: float = Field(default=2.0, ge=0.0)
    verbosity: int = Field(default=0, ge=0)
    quiet: bool = False
    season: str | None = None
    team_filter: list[str] | None = None
    competitions_path: Path | None = None

    model_config = {"arbitrary_types_allowed": True}

    @field_validator("data_dir", mode="before")
    @classmethod
    def _data_dir_to_path(cls, value: str | Path) -> Path:
        return Path(value)

    @field_validator("competitions_path", mode="before")
    @classmethod
    def _competitions_path_to_path(cls, value: str | Path | None) -> Path | None:
        if value is None:
            return None
        return Path(value)

    @property
    def catalog_path(self) -> Path:
        return _catalog_path(self.data_dir)

    @property
    def events_dir(self) -> Path:
        return _events_dir(self.data_dir)

    @property
    def raw_dir(self) -> Path:
        return _raw_dir(self.data_dir)

    @property
    def logs_dir(self) -> Path:
        return _logs_dir(self.data_dir)

    @property
    def reports_dir(self) -> Path:
        return _reports_dir(self.data_dir)

    def log_level(self) -> int:
        if self.quiet:
            return logging.WARNING
        if self.verbosity >= 1:
            return logging.DEBUG
        return logging.INFO

    def load_competition_rules(self) -> CompetitionRules:
        if self.competitions_path is None:
            text = _packaged_competitions_text()
        else:
            if not self.competitions_path.is_file():
                raise FileNotFoundError(
                    f"No se encontró competitions.yml en {self.competitions_path}"
                )
            text = self.competitions_path.read_text(encoding="utf-8")
        raw = yaml.safe_load(text) or {}
        return CompetitionRules.model_validate(raw)


def _packaged_competitions_text() -> str:
    """Read the bundled ``competitions.yml`` (works in editable and wheel installs)."""
    return (
        files("lpf.scraping.resources")
        .joinpath("competitions.yml")
        .read_text(encoding="utf-8")
    )


def default_competitions_path() -> Path:
    """Return the on-disk path of the packaged ``competitions.yml``.

    In an editable / src-layout install this is a regular file.  In a zipped
    wheel prefer :func:`Settings.load_competition_rules` with
    ``competitions_path=None``, which reads via ``importlib.resources``.
    """
    return Path(str(files("lpf.scraping.resources").joinpath("competitions.yml")))


def ensure_data_root(settings: Settings) -> None:
    """Create the data root, logs, and reports if they are missing.

    Event JSON is written under ``{año}/events/`` when a match is captured.
    The legacy ``events/`` and ``raw/`` trees are not created up front.
    Analytics never calls this: the loader requires an existing populated root.
    """
    for path in (
        settings.data_dir,
        settings.logs_dir,
        settings.reports_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)


def build_settings(
    *,
    data_dir: Path | str | None = None,
    workers: int = 2,
    delay: float = 2.0,
    verbosity: int = 0,
    quiet: bool = False,
    season: str | None = None,
    team_filter: list[str] | None = None,
    competitions_path: Path | None = None,
) -> Settings:
    """Build a :class:`Settings` instance with ``data_dir`` from the cascade.

    Passing ``data_dir=None`` (the default) applies
    :func:`lpf.core.config.resolve_data_root` with no explicit argument, so
    ``LPF_DATA_ROOT`` or ``./data`` wins.  An explicit path is treated as
    the top cascade level.

    The resolved root, ``logs/`` and ``reports/`` are created if they do
    not exist. Event files create ``{año}/events/`` when they are written.
    """
    resolution = resolve_data_root(explicit=data_dir)
    settings = Settings(
        data_dir=resolution.path,
        data_root_origin=resolution.origin,
        workers=workers,
        delay=delay,
        verbosity=verbosity,
        quiet=quiet,
        season=season,
        team_filter=team_filter,
        competitions_path=competitions_path,
    )
    ensure_data_root(settings)
    return settings
