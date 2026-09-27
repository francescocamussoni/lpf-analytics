"""Markdown reports for squads/crests support ingest (not event-by-event)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

SupportKind = str


def new_support_run_id(kind: SupportKind) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{kind}-{stamp}-{uuid4().hex[:8]}"


def write_support_report(
    data_root: Path,
    *,
    kind: SupportKind,
    run_id: str,
    run_status: str,
    torneo: str | None,
    delay: float,
    started_at: datetime,
    finished_at: datetime,
    counts: dict[str, Any],
    errors: list[str] | None = None,
) -> Path:
    """Write ``reports/{run_id}.md`` for a planteles or escudos batch."""
    report_path = data_root / "reports" / f"{run_id}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    title = {
        "squads": "Planteles (squads)",
        "crests": "Escudos (crests)",
        "birthdays": "Fechas de nacimiento (birthdays)",
    }.get(kind, kind)
    lines = [
        f"# Corrida de apoyo {run_id}",
        "",
        f"Ingesta de **{title}**: dimensión de apoyo, no event-by-event.",
        "No escribe `events/`.",
        "",
        "## Parámetros",
        "",
        f"- **run_id**: `{run_id}`",
        f"- **tipo**: `{kind}`",
        f"- **inicio**: {started_at.isoformat()}",
        f"- **fin**: {finished_at.isoformat()}",
        f"- **estado**: `{run_status}`",
        f"- **delay**: {delay}s",
        f"- **--torneo**: {torneo or '(todas las Season del desplegable)'}",
        "",
        "## Conteos",
        "",
        "| Métrica | Valor |",
        "|---------|------:|",
    ]
    for key, value in counts.items():
        display = ", ".join(str(item) for item in value) if isinstance(value, list) else value
        lines.append(f"| {key} | {display} |")
    lines.extend(["", "## Errores", ""])
    if errors:
        lines.extend(f"- {item}" for item in errors)
        lines.append("")
    else:
        lines.extend(["_Ninguno._", ""])
    lines.extend(
        [
            "## Nota",
            "",
            (
                "Planteles: feed `soccerdata/squads` de Player Stats. "
                "Escudos: imágenes de club. "
                "Fechas: feed `soccerdata/squads` de ficha de club (Teams); "
                "solo `dateOfBirth`, sin edad derivada."
            ),
            "",
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
