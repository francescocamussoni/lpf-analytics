"""Persistible markdown run reports."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from lpf.scraping.catalog.models import RunCounters, RunRecord, RunStatus
from lpf.scraping.settings import Settings


def _format_team_filter(team_filter: str | None) -> str:
    if not team_filter:
        return "all"
    return team_filter.replace(",", ", ")


def write_run_report(
    settings: Settings,
    run_record: RunRecord,
    *,
    status: RunStatus,
    counters: RunCounters,
    errors: Sequence[tuple[str, ...]],
    finished_at: datetime | None = None,
) -> Path:
    """Write data/reports/{run_id}.md and return the absolute path."""
    report_relpath = run_record.report_path or f"reports/{run_record.run_id}.md"
    report_path = settings.data_dir / report_relpath
    report_path.parent.mkdir(parents=True, exist_ok=True)

    finished = finished_at or datetime.now(run_record.started_at.tzinfo)
    perspective_balance = (
        counters.perspectives_skipped_complete
        + counters.perspectives_complete
        + counters.perspectives_partial
        + counters.perspectives_missing
    )
    lines = [
        f"# Corrida {run_record.run_id}",
        "",
        "## Parámetros",
        "",
        f"- **run_id**: `{run_record.run_id}`",
        f"- **inicio**: {run_record.started_at.isoformat()}",
        f"- **fin**: {finished.isoformat()}",
        f"- **estado**: `{status.value}`",
        f"- **workers**: {run_record.workers}",
        f"- **delay**: {settings.delay}s",
        f"- **--season**: {run_record.season_filter or '(todas)'}",
        f"- **--team**: {_format_team_filter(run_record.team_filter)}",
        "",
        "## Conteos",
        "",
        "| Métrica | Valor |",
        "|---------|------:|",
        f"| Torneos descubiertos | {counters.discovered_tournaments} |",
        f"| Partidos vistos | {counters.matches_seen} |",
        f"| Saltados (complete) | {counters.skipped_complete} |",
        f"| Intentados | {counters.attempted} |",
        f"| Completos | {counters.completed} |",
        f"| Parciales | {counters.partial} |",
        f"| Faltantes | {counters.missing} |",
        "",
        "## Perspectivas",
        "",
        "| Métrica | Valor |",
        "|---------|------:|",
        f"| Vistas | {counters.perspectives_seen} |",
        f"| Saltadas (complete) | {counters.perspectives_skipped_complete} |",
        f"| Intentadas | {counters.perspectives_attempted} |",
        f"| Completas | {counters.perspectives_complete} |",
        f"| Parciales | {counters.perspectives_partial} |",
        f"| Faltantes | {counters.perspectives_missing} |",
        "",
        (
            f"_Balance: saltadas + completas + parciales + faltantes = {perspective_balance} "
            f"(vistas = {counters.perspectives_seen})_"
        ),
        "",
    ]

    if errors:
        lines.extend(
            [
                "## Errores",
                "",
            ]
        )
        for error in errors:
            if len(error) >= 4:
                match_id, team_slug, rival_slug, message = error[:4]
                lines.append(
                    f"- `{match_id}` `{team_slug}/{rival_slug}`: {message}"
                )
            else:
                match_id, message = error[0], error[1]
                lines.append(f"- `{match_id}`: {message}")
        lines.append("")
    else:
        lines.extend(["## Errores", "", "_Ninguno._", ""])

    log_path = run_record.log_path or f"logs/{run_record.run_id}.jsonl"
    lines.extend(
        [
            "## Log",
            "",
            f"Detalle en `{settings.data_dir / log_path}`.",
            "",
            (
                "_Fuente canónica: feed `api.performfeed.com/soccerdata/matchevent` "
                "(no timeline HTML de la ficha)._"
            ),
            "",
        ]
    )

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def format_status_summary(
    settings: Settings,
    last_run: dict[str, Any] | None,
) -> str:
    """One-line hint for the status command."""
    if not last_run or not last_run.get("report_path"):
        return ""
    return str(settings.data_dir / last_run["report_path"])
