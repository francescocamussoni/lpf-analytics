"""Rich terminal logging and JSONL persistence."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.logging import RichHandler

from events_scrapper.config import Settings

Phase = str  # discover | reconcile | capture | skip | store | report


class JsonlFormatter(logging.Formatter):
    """Emit one JSON object per log line."""

    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "level": record.levelname,
            "phase": getattr(record, "phase", "general"),
            "message": record.getMessage(),
        }
        match_id = getattr(record, "source_match_id", None)
        if match_id:
            payload["source_match_id"] = match_id
        error_type = getattr(record, "error_type", None)
        if error_type:
            payload["error_type"] = error_type
        return json.dumps(payload, ensure_ascii=False)


class RunLogger:
    """Dual logger: Rich console for the operator, JSONL file for audit."""

    def __init__(
        self,
        settings: Settings,
        run_id: str,
        log_relpath: str | Path,
    ) -> None:
        self.settings = settings
        self.run_id = run_id
        self.console = Console(stderr=True)
        log_path = settings.data_dir / Path(log_relpath)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        self._logger = logging.getLogger(f"events_scrapper.run.{run_id}")
        self._logger.handlers.clear()
        self._logger.setLevel(logging.DEBUG)
        self._logger.propagate = False

        rich_handler = RichHandler(
            console=self.console,
            show_time=True,
            show_path=False,
            markup=False,
            rich_tracebacks=True,
        )
        rich_handler.setLevel(settings.log_level())
        self._logger.addHandler(rich_handler)

        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(JsonlFormatter(run_id))
        self._logger.addHandler(file_handler)

        self.log_path = log_path

    def _log(
        self,
        level: int,
        message: str,
        *,
        phase: Phase = "general",
        source_match_id: str | None = None,
        error_type: str | None = None,
    ) -> None:
        extra: dict[str, Any] = {"phase": phase}
        if source_match_id:
            extra["source_match_id"] = source_match_id
        if error_type:
            extra["error_type"] = error_type
        self._logger.log(level, message, extra=extra)

    def debug(
        self,
        message: str,
        *,
        phase: Phase = "general",
        source_match_id: str | None = None,
    ) -> None:
        self._log(
            logging.DEBUG,
            message,
            phase=phase,
            source_match_id=source_match_id,
        )

    def info(
        self,
        message: str,
        *,
        phase: Phase = "general",
        source_match_id: str | None = None,
    ) -> None:
        self._log(
            logging.INFO,
            message,
            phase=phase,
            source_match_id=source_match_id,
        )

    def warning(
        self,
        message: str,
        *,
        phase: Phase = "general",
        source_match_id: str | None = None,
    ) -> None:
        self._log(
            logging.WARNING,
            message,
            phase=phase,
            source_match_id=source_match_id,
        )

    def error(
        self,
        message: str,
        *,
        phase: Phase = "general",
        source_match_id: str | None = None,
        error_type: str | None = None,
    ) -> None:
        self._log(
            logging.ERROR,
            message,
            phase=phase,
            source_match_id=source_match_id,
            error_type=error_type,
        )


def console_only(settings: Settings) -> RunLogger:
    """Logger without a run id (status/discover stubs)."""
    return RunLogger(settings, run_id="no-run", log_relpath="logs/console.jsonl")
