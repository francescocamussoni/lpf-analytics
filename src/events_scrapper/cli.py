"""CLI: run, discover, status."""

from __future__ import annotations

import signal
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Optional

import typer

from events_scrapper import __version__
from events_scrapper.capture.process import (
    BatchProcessResult,
    ProcessOutcome,
    _merge_perspective_stats,
    is_match_fully_skippable,
    match_capture_needs_fetch,
    process_one_match,
    process_pending_matches,
)
from events_scrapper.catalog.db import open_catalog
from events_scrapper.catalog.models import Coverage, RunCounters, RunStatus
from events_scrapper.config import Settings, build_settings
from events_scrapper.discover.fixtures import run_discovery
from events_scrapper.logutil import RunLogger
from events_scrapper.normalize.events import extract_match_id_from_url
from events_scrapper.report.run_report import write_run_report

app = typer.Typer(
    name="events_scrapper",
    help="Pipeline event-by-event de partidos (Liga Profesional Argentina).",
    no_args_is_help=True,
)

_abort_event = threading.Event()


def _settings_from_options(
    data_dir: Path,
    workers: int,
    delay: float,
    verbose: int,
    quiet: bool,
    season: Optional[str],
    team: Optional[list[str]] = None,
) -> Settings:
    clamped_workers = max(1, min(4, workers))
    return build_settings(
        data_dir=data_dir,
        workers=clamped_workers,
        delay=delay,
        verbosity=verbose,
        quiet=quiet,
        season=season,
        team_filter=team,
    )


def _handle_sigint(signum: int, frame: object | None) -> None:
    _abort_event.set()
    typer.echo("\nAbortando… (Ctrl+C)", err=True)


def _install_sigint_handler() -> None:
    signal.signal(signal.SIGINT, _handle_sigint)


def _run_full_pipeline(
    catalog,
    settings: Settings,
    logger: RunLogger,
    run_record,
    rules,
) -> tuple[RunCounters, list[tuple[str, str]], RunStatus, bool]:
    """Discover → reconcile → capture gaps. Returns counters, errors, status, aborted."""
    counters = RunCounters()
    errors: list[tuple[str, str]] = []
    aborted = False

    if _abort_event.is_set():
        return counters, errors, RunStatus.ABORTED, True

    logger.info("Descubriendo torneos y partidos", phase="discover")
    try:
        discovery = run_discovery(
            catalog,
            settings,
            logger,
            rules,
            season_filter=settings.season,
            headless=True,
        )
    except Exception as exc:
        from events_scrapper.discover.browser import DiscoveryBrowserError

        if isinstance(exc, DiscoveryBrowserError):
            logger.error(str(exc), phase="discover", error_type="DiscoveryBrowserError")
            raise typer.Exit(code=3) from exc
        raise

    if not discovery.tournaments:
        logger.error(
            "No se encontraron torneos allowlisted de primera división argentina",
            phase="discover",
            error_type="NoTournaments",
        )
        raise typer.Exit(code=1)

    counters.discovered_tournaments = len(discovery.tournaments)
    for tournament in discovery.tournaments:
        typer.echo(f"TORNEO {tournament.slug}: {tournament.display_name}")

    if _abort_event.is_set():
        counters.matches_seen = catalog.match_count()
        return counters, errors, RunStatus.ABORTED, True

    reconcile_stats = catalog.reconcile_filesystem(logger)
    logger.info(
        f"Reconcile: {reconcile_stats.imported_from_disk} importados, "
        f"{reconcile_stats.gaps_opened} gaps, "
        f"{reconcile_stats.backfilled_perspectives} perspectivas backfill",
        phase="reconcile",
    )

    counters.matches_seen = catalog.match_count()
    batch: BatchProcessResult = process_pending_matches(
        catalog,
        settings,
        logger,
        season_filter=settings.season,
        abort_event=_abort_event,
    )
    counters.skipped_complete = batch.counters.skipped_complete
    counters.attempted = batch.counters.attempted
    counters.completed = batch.counters.completed
    counters.partial = batch.counters.partial
    counters.missing = batch.counters.missing
    errors.extend(batch.errors)
    aborted = batch.aborted or _abort_event.is_set()

    for match_id, message in errors:
        typer.echo(f"FAIL {match_id}: {message}")

    if aborted:
        status = RunStatus.ABORTED
    elif counters.partial or counters.missing:
        status = RunStatus.INCOMPLETE
    else:
        status = RunStatus.COMPLETE

    return counters, errors, status, aborted


@app.callback()
def _root() -> None:
    """Pipeline event-by-event de partidos (Liga Profesional Argentina)."""


@app.command("version")
def version_cmd() -> None:
    """Show package version."""
    typer.echo(__version__)


@app.command()
def run(
    data_dir: Annotated[Path, typer.Option("--data-dir", help="Raíz de datos")] = Path(
        "data"
    ),
    match_url: Annotated[
        Optional[str],
        typer.Option("--match-url", help="URL de ficha pública de un partido"),
    ] = None,
    season_slug: Annotated[
        Optional[str],
        typer.Option("--season-slug", help="Slug de carpeta temporada (override)"),
    ] = None,
    kickoff_date: Annotated[
        Optional[str],
        typer.Option("--kickoff-date", help="Fecha YYYY-MM-DD (override)"),
    ] = None,
    season: Annotated[
        Optional[str], typer.Option("--season", help="Solo esta temporada (slug)")
    ] = None,
    team: Annotated[
        Optional[list[str]],
        typer.Option(
            "--team",
            help="Slug de equipo objetivo (repetible; ej. rosario-central)",
        ),
    ] = None,
    workers: Annotated[
        int, typer.Option("--workers", min=1, max=4, help="Workers de captura")
    ] = 2,
    delay: Annotated[
        float, typer.Option("--delay", help="Segundos mínimos entre fichas")
    ] = 2.0,
    verbose: Annotated[int, typer.Option("-v", "--verbose", count=True)] = 0,
    quiet: Annotated[bool, typer.Option("--quiet", help="Solo WARNING+")] = False,
) -> None:
    """Recolecta eventos de forma incremental."""
    _abort_event.clear()
    _install_sigint_handler()

    settings = _settings_from_options(
        data_dir, workers, delay, verbose, quiet, season, team
    )
    catalog = open_catalog(settings)
    run_record = catalog.start_run(
        workers=settings.workers,
        season_filter=settings.season,
        team_filter=settings.team_filter,
    )
    logger = RunLogger(settings, run_record.run_id, run_record.log_path or "logs/run.jsonl")

    try:
        rules = settings.load_competition_rules()
    except FileNotFoundError as exc:
        logger.error(str(exc), phase="report", error_type="ConfigError")
        catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
        catalog.close()
        raise typer.Exit(code=1) from exc

    logger.info(
        f"Inicio de corrida {run_record.run_id} (workers={settings.workers}, delay={settings.delay}s)",
        phase="report",
    )
    if settings.season:
        logger.info(f"Filtro temporada: {settings.season}", phase="report")

    if settings.team_filter:
        logger.info(
            f"Filtro equipo: {', '.join(settings.team_filter)}",
            phase="report",
        )

    if match_url:
        source_match_id = extract_match_id_from_url(match_url)
        if not (
            source_match_id
            and (
                is_match_fully_skippable(
                    catalog, source_match_id, team_filter=settings.team_filter
                )
                or not match_capture_needs_fetch(
                    catalog,
                    settings,
                    source_match_id,
                    season_slug=season_slug or settings.season,
                    team_filter=settings.team_filter,
                )
            )
        ):
            typer.echo(f"FETCH {match_url}")
        result = process_one_match(
            catalog,
            settings,
            logger,
            match_url=match_url,
            season_slug=season_slug or settings.season,
            kickoff_date=kickoff_date,
            source_match_id=source_match_id,
        )
        counters = RunCounters(matches_seen=1)
        _merge_perspective_stats(counters, result.perspective_stats)
        if result.outcome == ProcessOutcome.SKIP:
            counters.skipped_complete = 1
            if result.source_match_id and not result.perspective_stats.perspectives_seen:
                typer.echo(f"SKIP {result.source_match_id}: {result.message}")
            exit_code = 0
            run_status = RunStatus.COMPLETE
        elif result.outcome == ProcessOutcome.OK:
            counters.attempted = 1
            counters.completed = 1
            exit_code = 0
            run_status = RunStatus.COMPLETE
        else:
            counters.attempted = 1
            if result.coverage == Coverage.PARTIAL:
                counters.partial = 1
            else:
                counters.missing = 1
            if not result.perspective_stats.perspectives_missing:
                typer.echo(
                    f"FAIL {result.source_match_id or match_url}: {result.message}"
                )
            exit_code = 0 if not counters.partial and not counters.missing else 0
            run_status = RunStatus.INCOMPLETE

        errors: list[tuple[str, str]] = []
        if result.outcome == ProcessOutcome.FAIL and result.source_match_id:
            errors.append((result.source_match_id, result.message))

        finished_at = datetime.now(timezone.utc)
        write_run_report(
            settings,
            run_record,
            status=run_status,
            counters=counters,
            errors=errors,
            finished_at=finished_at,
        )
        catalog.finish_run(run_record.run_id, run_status, counters)
        logger.info(
            f"Corrida finalizada. Reporte: {settings.data_dir / run_record.report_path}",
            phase="report",
        )
        catalog.close()
        raise typer.Exit(code=0)

    try:
        counters, errors, run_status, aborted = _run_full_pipeline(
            catalog, settings, logger, run_record, rules
        )
    except typer.Exit:
        catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
        catalog.close()
        raise

    finished_at = datetime.now(timezone.utc)
    report_path = write_run_report(
        settings,
        run_record,
        status=run_status,
        counters=counters,
        errors=errors,
        finished_at=finished_at,
    )
    catalog.finish_run(run_record.run_id, run_status, counters)

    typer.echo(
        f"\nResumen: {counters.completed} OK, {counters.skipped_complete} SKIP, "
        f"{counters.partial} partial, {counters.missing} missing"
    )
    typer.echo(f"Reporte: {report_path}")
    logger.info(f"Corrida finalizada ({run_status.value}). Log: {logger.log_path}", phase="report")
    catalog.close()

    if aborted:
        raise typer.Exit(code=2)
    raise typer.Exit(code=0)


@app.command()
def discover(
    data_dir: Annotated[Path, typer.Option("--data-dir")] = Path("data"),
    season: Annotated[Optional[str], typer.Option("--season")] = None,
    team: Annotated[
        Optional[list[str]],
        typer.Option(
            "--team",
            help="Slug de equipo objetivo (repetible; filtra partidos descubiertos)",
        ),
    ] = None,
    verbose: Annotated[int, typer.Option("-v", "--verbose", count=True)] = 0,
    quiet: Annotated[bool, typer.Option("--quiet")] = False,
) -> None:
    """Enumera torneos allowlisted y partidos en el catálogo."""
    settings = _settings_from_options(data_dir, 2, 2.0, verbose, quiet, season, team)
    catalog = open_catalog(settings)
    run_record = catalog.start_run(
        workers=1,
        season_filter=season,
        team_filter=team,
    )
    logger = RunLogger(settings, run_record.run_id, run_record.log_path or "logs/discover.jsonl")

    try:
        rules = settings.load_competition_rules()
    except FileNotFoundError as exc:
        logger.error(str(exc), phase="discover", error_type="ConfigError")
        catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
        catalog.close()
        raise typer.Exit(code=1) from exc

    logger.info("Inicio de descubrimiento", phase="discover")
    try:
        result = run_discovery(
            catalog,
            settings,
            logger,
            rules,
            season_filter=season,
            team_filter=team,
            headless=True,
        )
    except Exception as exc:
        from events_scrapper.discover.browser import DiscoveryBrowserError

        if isinstance(exc, DiscoveryBrowserError):
            logger.error(str(exc), phase="discover", error_type="DiscoveryBrowserError")
            catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
            catalog.close()
            raise typer.Exit(code=3) from exc
        logger.error(str(exc), phase="discover", error_type=type(exc).__name__)
        catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
        catalog.close()
        raise typer.Exit(code=1) from exc

    if not result.tournaments:
        logger.error(
            "No se encontraron torneos allowlisted de primera división argentina",
            phase="discover",
            error_type="NoTournaments",
        )
        catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
        catalog.close()
        raise typer.Exit(code=1)

    for tournament in result.tournaments:
        typer.echo(f"TORNEO {tournament.slug}: {tournament.display_name}")

    typer.echo(
        f"OK {len(result.tournaments)} torneo(s), {len(result.matches)} partido(s)"
    )
    catalog.finish_run(run_record.run_id, RunStatus.COMPLETE)
    logger.info(
        f"Descubrimiento completo: {len(result.tournaments)} torneos, "
        f"{len(result.matches)} partidos",
        phase="discover",
    )
    catalog.close()
    raise typer.Exit(code=0)


@app.command()
def status(
    data_dir: Annotated[Path, typer.Option("--data-dir")] = Path("data"),
    team: Annotated[
        Optional[list[str]],
        typer.Option(
            "--team",
            help="Filtrar resumen de perspectivas por slug de equipo",
        ),
    ] = None,
) -> None:
    """Resume cobertura del catálogo."""
    settings = build_settings(data_dir=data_dir, team_filter=team)
    catalog = open_catalog(settings)

    typer.echo(f"Catálogo: {settings.catalog_path}")
    typer.echo(f"Torneos: {catalog.tournament_count()}")
    typer.echo(f"Partidos: {catalog.match_count()}")

    coverage = catalog.coverage_counts()
    if coverage:
        typer.echo("\nCobertura (partidos):")
        for key, count in sorted(coverage.items()):
            typer.echo(f"  {key}: {count}")
    else:
        typer.echo("\nCobertura (partidos): (sin partidos)")

    perspective_coverage = catalog.perspective_coverage_counts(team_filter=team)
    if perspective_coverage:
        typer.echo("\nCobertura (perspectivas):")
        for key, count in sorted(perspective_coverage.items()):
            typer.echo(f"  {key}: {count}")
    else:
        typer.echo("\nCobertura (perspectivas): (sin perspectivas)")

    if team and len(team) == 1:
        by_team = catalog.perspective_summary_for_team(team[0])
        if by_team:
            typer.echo(f"\nPerspectivas como `{team[0]}`:")
            for key, count in sorted(by_team.items()):
                typer.echo(f"  {key}: {count}")

    by_tournament = catalog.coverage_counts_by_tournament()
    if by_tournament:
        typer.echo("\nPor torneo (partidos):")
        for row in by_tournament:
            typer.echo(
                f"  {row['display_name']} [{row['slug']}] "
                f"{row['coverage']}: {row['n']}"
            )

    last_run = catalog.get_last_run()
    if last_run:
        typer.echo("\nÚltima corrida:")
        typer.echo(f"  run_id: {last_run['run_id']}")
        typer.echo(f"  status: {last_run['status']}")
        if last_run.get("team_filter"):
            typer.echo(f"  team_filter: {last_run['team_filter']}")
        if any(
            last_run.get(key)
            for key in (
                "perspectives_seen",
                "perspectives_skipped_complete",
                "perspectives_attempted",
                "perspectives_complete",
                "perspectives_partial",
                "perspectives_missing",
            )
        ):
            typer.echo("  perspectivas:")
            typer.echo(f"    seen: {last_run.get('perspectives_seen', 0)}")
            typer.echo(
                f"    skipped: {last_run.get('perspectives_skipped_complete', 0)}"
            )
            typer.echo(f"    attempted: {last_run.get('perspectives_attempted', 0)}")
            typer.echo(f"    complete: {last_run.get('perspectives_complete', 0)}")
            typer.echo(f"    partial: {last_run.get('perspectives_partial', 0)}")
            typer.echo(f"    missing: {last_run.get('perspectives_missing', 0)}")
        if last_run.get("report_path"):
            report = settings.data_dir / last_run["report_path"]
            typer.echo(f"  reporte: {report}")
        if last_run.get("log_path"):
            typer.echo(f"  log: {settings.data_dir / last_run['log_path']}")

    catalog.close()


def main() -> None:
    app()


if __name__ == "__main__":
    main()
