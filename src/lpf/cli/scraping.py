"""``lpf scrape`` commands: discover, run, status.

Domain imports (``lpf.scraping.*``) happen inside each command so that
``import lpf.cli.scraping`` does not pull Playwright.  Selector flags are
``--torneo`` / ``--equipo`` (FR-008).
"""

import signal
import threading
from datetime import UTC, datetime
from typing import Annotated, Any

import typer

from lpf.cli.output import build_envelope, emit_stderr, render
from lpf.core.config import DataRootResolution
from lpf.core.coverage import CoverageSummary

_abort_event = threading.Event()


def emit_progress(message: str) -> None:
    """Route FETCH / SKIP / FAIL progress to stderr so stdout stays free (FR-008b, R8)."""
    emit_stderr(message)


def _state(ctx: typer.Context) -> dict[str, Any]:
    obj = ctx.ensure_object(dict)
    return obj


def _settings(
    ctx: typer.Context,
    *,
    torneo: str | None,
    equipo: list[str] | None,
    workers: int = 2,
    delay: float = 2.0,
) -> Any:
    from lpf.scraping.settings import build_settings

    state = _state(ctx)
    return build_settings(
        data_dir=state.get("data_dir"),
        workers=max(1, min(18, workers)),
        delay=delay,
        verbosity=int(state.get("verbose") or 0),
        quiet=bool(state.get("quiet")),
        season=torneo,
        team_filter=equipo,
    )


def _json_mode(ctx: typer.Context) -> bool:
    return bool(_state(ctx).get("json"))


def _data_root(settings: Any) -> DataRootResolution:
    """Use the scrape settings resolution in the JSON envelope (T050)."""
    return DataRootResolution(settings.data_dir, settings.data_root_origin)


def _emit(ctx: typer.Context, payload: dict[str, Any]) -> None:
    render(payload, json_mode=_json_mode(ctx))


def _coverage_summary(counts: dict[str, int]) -> CoverageSummary:
    complete = int(counts.get("complete", 0))
    partial = int(counts.get("partial", 0))
    missing = int(counts.get("missing", 0))
    unknown = int(counts.get("unknown", 0))
    return CoverageSummary(
        complete=complete,
        partial=partial,
        missing=missing,
        unknown=unknown,
        total=complete + partial + missing + unknown,
    )


def _handle_sigint(signum: int, frame: object | None) -> None:
    _abort_event.set()
    emit_stderr("Abortando… (Ctrl+C)")


def _install_sigint_handler() -> None:
    signal.signal(signal.SIGINT, _handle_sigint)


def _run_full_pipeline(catalog: Any, settings: Any, logger: Any) -> tuple[Any, list[tuple[str, ...]], Any, bool]:
    from lpf.scraping.capture.process import process_pending_matches
    from lpf.scraping.catalog.models import RunCounters, RunStatus
    from lpf.scraping.discover.browser import DiscoveryBrowserError
    from lpf.scraping.discover.fixtures import run_discovery

    counters = RunCounters()
    errors: list[tuple[str, ...]] = []

    if _abort_event.is_set():
        return counters, errors, RunStatus.ABORTED, True

    logger.info("Descubriendo torneos y partidos", phase="discover")
    try:
        discovery = run_discovery(
            catalog,
            settings,
            logger,
            settings.load_competition_rules(),
            season_filter=settings.season,
            headless=True,
        )
    except DiscoveryBrowserError as exc:
        logger.error(str(exc), phase="discover", error_type="DiscoveryBrowserError")
        raise typer.Exit(code=3) from exc

    if not discovery.tournaments:
        logger.error(
            "No se encontraron torneos allowlisted de primera división argentina",
            phase="discover",
            error_type="NoTournaments",
        )
        raise typer.Exit(code=1)

    counters.discovered_tournaments = len(discovery.tournaments)
    for tournament in discovery.tournaments:
        emit_progress(f"TORNEO {tournament.slug}: {tournament.display_name}")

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
    batch = process_pending_matches(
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
        emit_progress(f"FAIL {match_id}: {message}")

    if aborted:
        status = RunStatus.ABORTED
    elif counters.partial or counters.missing:
        status = RunStatus.INCOMPLETE
    else:
        status = RunStatus.COMPLETE
    return counters, errors, status, aborted


def register_scrape_commands(scrape_app: typer.Typer) -> None:
    """Attach discover / run / status to the ``scrape`` Typer group."""

    @scrape_app.command("discover")
    def discover(
        ctx: typer.Context,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        equipo: Annotated[
            list[str] | None,
            typer.Option("--equipo", help="Team slug (repeatable)"),
        ] = None,
    ) -> None:
        """Enumerate allowlisted tournaments and catalogued matches."""
        from lpf.scraping.catalog.db import open_catalog
        from lpf.scraping.catalog.models import RunStatus
        from lpf.scraping.discover.browser import DiscoveryBrowserError
        from lpf.scraping.discover.fixtures import run_discovery
        from lpf.scraping.logutil import RunLogger

        settings = _settings(ctx, torneo=torneo, equipo=equipo)
        catalog = open_catalog(settings)
        run_record = catalog.start_run(
            workers=1,
            season_filter=torneo,
            team_filter=equipo,
        )
        logger = RunLogger(
            settings, run_record.run_id, run_record.log_path or "logs/discover.jsonl"
        )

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
                season_filter=torneo,
                team_filter=equipo,
                headless=True,
            )
        except DiscoveryBrowserError as exc:
            logger.error(str(exc), phase="discover", error_type="DiscoveryBrowserError")
            catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
            catalog.close()
            raise typer.Exit(code=3) from exc
        except Exception as exc:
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

        catalog.finish_run(run_record.run_id, RunStatus.COMPLETE)
        logger.info(
            f"Descubrimiento completo: {len(result.tournaments)} torneos, "
            f"{len(result.matches)} partidos",
            phase="discover",
        )
        catalog.close()

        _emit(
            ctx,
            build_envelope(
                command="scrape discover",
                data_root=_data_root(settings),
                selectors={"torneo": torneo, "equipo": equipo},
                result={
                    "tournaments": [
                        {"slug": item.slug, "display_name": item.display_name}
                        for item in result.tournaments
                    ],
                    "tournament_count": len(result.tournaments),
                    "match_count": len(result.matches),
                },
            ),
        )
        raise typer.Exit(code=0)

    @scrape_app.command("run")
    def run(
        ctx: typer.Context,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        equipo: Annotated[
            list[str] | None,
            typer.Option("--equipo", help="Team slug (repeatable)"),
        ] = None,
        match_url: Annotated[str | None, typer.Option("--match-url")] = None,
        workers: Annotated[int, typer.Option("--workers")] = 2,
        delay: Annotated[float, typer.Option("--delay")] = 2.0,
    ) -> None:
        """Capture coverage gaps incrementally."""
        from lpf.scraping.capture.process import (
            ProcessOutcome,
            _merge_perspective_stats,
            is_match_fully_skippable,
            match_capture_needs_fetch,
            process_one_match,
        )
        from lpf.scraping.catalog.db import open_catalog
        from lpf.scraping.catalog.models import Coverage, RunCounters, RunStatus
        from lpf.scraping.logutil import RunLogger
        from lpf.scraping.normalize.events import extract_match_id_from_url
        from lpf.scraping.report.run_report import write_run_report

        _abort_event.clear()
        _install_sigint_handler()

        settings = _settings(
            ctx, torneo=torneo, equipo=equipo, workers=workers, delay=delay
        )
        catalog = open_catalog(settings)
        run_record = catalog.start_run(
            workers=settings.workers,
            season_filter=settings.season,
            team_filter=settings.team_filter,
        )
        logger = RunLogger(
            settings, run_record.run_id, run_record.log_path or "logs/run.jsonl"
        )

        try:
            settings.load_competition_rules()
        except FileNotFoundError as exc:
            logger.error(str(exc), phase="report", error_type="ConfigError")
            catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
            catalog.close()
            raise typer.Exit(code=1) from exc

        logger.info(
            f"Inicio de corrida {run_record.run_id} "
            f"(workers={settings.workers}, delay={settings.delay}s)",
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
                        season_slug=torneo or settings.season,
                        team_filter=settings.team_filter,
                    )
                )
            ):
                emit_progress(f"FETCH {match_url}")
            result = process_one_match(
                catalog,
                settings,
                logger,
                match_url=match_url,
                season_slug=torneo or settings.season,
                source_match_id=source_match_id,
            )
            counters = RunCounters(matches_seen=1)
            _merge_perspective_stats(counters, result.perspective_stats)
            if result.outcome == ProcessOutcome.SKIP:
                counters.skipped_complete = 1
                if result.source_match_id and not result.perspective_stats.perspectives_seen:
                    emit_progress(f"SKIP {result.source_match_id}: {result.message}")
                run_status = RunStatus.COMPLETE
            elif result.outcome == ProcessOutcome.OK:
                counters.attempted = 1
                counters.completed = 1
                run_status = RunStatus.COMPLETE
            else:
                counters.attempted = 1
                if result.coverage == Coverage.PARTIAL:
                    counters.partial = 1
                else:
                    counters.missing = 1
                if not result.perspective_stats.perspectives_missing:
                    emit_progress(
                        f"FAIL {result.source_match_id or match_url}: {result.message}"
                    )
                run_status = RunStatus.INCOMPLETE

            errors: list[tuple[str, ...]] = []
            if result.outcome == ProcessOutcome.FAIL and result.source_match_id:
                errors.append((result.source_match_id, result.message))

            finished_at = datetime.now(UTC)
            report_path = write_run_report(
                settings,
                run_record,
                status=run_status,
                counters=counters,
                errors=errors,
                finished_at=finished_at,
            )
            catalog.finish_run(run_record.run_id, run_status, counters)
            catalog.close()
            _emit(
                ctx,
                build_envelope(
                    command="scrape run",
                    data_root=_data_root(settings),
                    selectors={"torneo": torneo, "equipo": equipo, "partido": source_match_id},
                    result={
                        "completed": counters.completed,
                        "skipped": counters.skipped_complete,
                        "partial": counters.partial,
                        "missing": counters.missing,
                        "report_path": str(report_path),
                    },
                ),
            )
            raise typer.Exit(code=0)

        try:
            counters, errors, run_status, aborted = _run_full_pipeline(
                catalog, settings, logger
            )
        except typer.Exit:
            catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
            catalog.close()
            raise

        finished_at = datetime.now(UTC)
        report_path = write_run_report(
            settings,
            run_record,
            status=run_status,
            counters=counters,
            errors=errors,
            finished_at=finished_at,
        )
        catalog.finish_run(run_record.run_id, run_status, counters)
        catalog.close()

        _emit(
            ctx,
            build_envelope(
                command="scrape run",
                data_root=_data_root(settings),
                selectors={"torneo": torneo, "equipo": equipo},
                result={
                    "completed": counters.completed,
                    "skipped": counters.skipped_complete,
                    "partial": counters.partial,
                    "missing": counters.missing,
                    "report_path": str(report_path),
                    "run_status": run_status.value,
                },
            ),
        )
        raise typer.Exit(code=1 if aborted else 0)

    @scrape_app.command("status")
    def status(
        ctx: typer.Context,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        equipo: Annotated[
            list[str] | None,
            typer.Option("--equipo", help="Team slug (repeatable)"),
        ] = None,
    ) -> None:
        """Show coverage by match and perspective; last run."""
        from lpf.scraping.catalog.db import open_catalog

        settings = _settings(ctx, torneo=torneo, equipo=equipo)
        catalog = open_catalog(settings)

        match_counts = catalog.coverage_counts()
        perspective_counts = catalog.perspective_coverage_counts(team_filter=equipo)
        by_tournament = catalog.coverage_counts_by_tournament()
        if torneo:
            by_tournament = [row for row in by_tournament if row.get("slug") == torneo]

        last_run = catalog.get_last_run()
        team_summary = None
        if equipo and len(equipo) == 1:
            team_summary = catalog.perspective_summary_for_team(equipo[0])
        tournament_count = catalog.tournament_count()
        catalog.close()

        _emit(
            ctx,
            build_envelope(
                command="scrape status",
                data_root=_data_root(settings),
                selectors={"torneo": torneo, "equipo": equipo},
                coverage=_coverage_summary(match_counts),
                result={
                    "catalog_path": str(settings.catalog_path),
                    "tournaments": tournament_count,
                    "matches": sum(match_counts.values()),
                    "match_coverage": match_counts,
                    "perspective_coverage": perspective_counts,
                    "by_tournament": by_tournament,
                    "team_perspectives": team_summary,
                    "last_run": last_run,
                },
            ),
        )
        raise typer.Exit(code=0)
