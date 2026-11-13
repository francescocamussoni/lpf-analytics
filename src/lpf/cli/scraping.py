"""``lpf scrape`` commands: discover, events, status, support ingest, full.

Domain imports (``lpf.scraping.*``) happen inside each command so that
``import lpf.cli.scraping`` does not pull Playwright.  Selector flags are
``--torneo`` / ``--equipo`` (FR-008).
"""

import signal
import threading
from dataclasses import dataclass, field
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
    equipo: list[str] | None = None,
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


def _support_run_status(*, ok: bool, had_failures: bool, aborted: bool) -> str:
    if aborted:
        return "aborted"
    if ok and had_failures:
        return "incomplete"
    if ok:
        return "complete"
    return "failed"


@dataclass
class StepOutcome:
    """Result of one scrape step, without emitting an envelope or exiting."""

    exit_code: int
    result: dict[str, Any] = field(default_factory=dict)
    envelope_status: str = "ok"
    emit_envelope: bool = True
    selectors: dict[str, Any] | None = None
    data_root: DataRootResolution | None = None


def _exit_code_from_typer(exc: typer.Exit) -> int:
    code = getattr(exc, "exit_code", None)
    if code is None:
        code = getattr(exc, "code", 1)
    return int(code) if code is not None else 1


def _emit_outcome(ctx: typer.Context, command: str, outcome: StepOutcome) -> None:
    if not outcome.emit_envelope or outcome.data_root is None:
        return
    _emit(
        ctx,
        build_envelope(
            command=command,
            status=outcome.envelope_status,
            data_root=outcome.data_root,
            selectors=outcome.selectors or {},
            result=outcome.result,
        ),
    )


def _step_entry(outcome: StepOutcome) -> dict[str, Any]:
    body = dict(outcome.result)
    body["exit_code"] = outcome.exit_code
    return body


def _finish_support_command(
    settings: Any,
    *,
    kind: str,
    torneo: str | None,
    run_status: str,
    result_body: dict[str, Any],
    counts: dict[str, Any],
    errors: list[str],
    started_at: datetime,
    aborted: bool,
    success: bool,
    selectors: dict[str, Any] | None = None,
) -> StepOutcome:
    from lpf.scraping.report.support_report import new_support_run_id, write_support_report

    finished_at = datetime.now(UTC)
    run_id = new_support_run_id(kind)
    report_path = write_support_report(
        settings.data_dir,
        kind=kind,
        run_id=run_id,
        run_status=run_status,
        torneo=torneo,
        delay=settings.delay,
        started_at=started_at,
        finished_at=finished_at,
        counts=counts,
        errors=errors or None,
    )
    body = dict(result_body)
    body["run_status"] = run_status
    body["report_path"] = str(report_path)
    envelope_status = "error" if run_status in {"failed", "aborted"} and not success else "ok"
    return StepOutcome(
        exit_code=1 if aborted or not success else 0,
        result=body,
        envelope_status=envelope_status,
        selectors=selectors if selectors is not None else {"torneo": torneo},
        data_root=_data_root(settings),
    )


def _season_slug_and_phase(
    anio: int | None, torneo: str | None
) -> tuple[str | None, str | None]:
    """Map ``--anio`` / ``--torneo`` to a calendar slug and a phase filter."""
    if torneo is not None and anio is None:
        raise typer.BadParameter("torneo requiere anio")
    if torneo is not None and torneo not in {"apertura", "clausura"}:
        raise typer.BadParameter("torneo debe ser apertura o clausura")
    season_slug = f"liga-profesional-argentina-{anio}" if anio is not None else None
    return season_slug, torneo


def _run_events_pipeline(
    catalog: Any,
    settings: Any,
    logger: Any,
    *,
    torneo_filter: str | None = None,
) -> tuple[Any, list[tuple[str, ...]], Any, bool]:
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
        f"{reconcile_stats.backfilled_perspectives} perspectivas backfill, "
        f"{reconcile_stats.backfilled_scores} marcadores oficiales",
        phase="reconcile",
    )

    counters.matches_seen = catalog.match_count()
    batch = process_pending_matches(
        catalog,
        settings,
        logger,
        season_filter=settings.season,
        torneo_filter=torneo_filter,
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


def run_events_step(
    ctx: typer.Context,
    *,
    torneo: str | None,
    equipo: list[str] | None,
    match_url: str | None,
    workers: int,
    delay: float,
    anio: int | None = None,
    season_slug: str | None = None,
) -> StepOutcome:
    """Capture matchevent coverage gaps. Does not emit an envelope or exit."""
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
        ctx, torneo=season_slug, equipo=equipo, workers=workers, delay=delay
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
        return StepOutcome(
            exit_code=1,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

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
                    season_slug=season_slug or settings.season,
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
            season_slug=season_slug or settings.season,
            source_match_id=source_match_id,
            torneo_filter=torneo,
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
        return StepOutcome(
            exit_code=0,
            result={
                "completed": counters.completed,
                "skipped": counters.skipped_complete,
                "partial": counters.partial,
                "missing": counters.missing,
                "report_path": str(report_path),
            },
            selectors={
                "anio": anio,
                "torneo": torneo,
                "equipo": equipo,
                "partido": source_match_id,
            },
            data_root=_data_root(settings),
        )

    try:
        counters, errors, run_status, aborted = _run_events_pipeline(
            catalog, settings, logger, torneo_filter=torneo
        )
    except typer.Exit as exc:
        catalog.finish_run(run_record.run_id, RunStatus.INCOMPLETE)
        catalog.close()
        return StepOutcome(
            exit_code=_exit_code_from_typer(exc),
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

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
    return StepOutcome(
        exit_code=1 if aborted else 0,
        result={
            "completed": counters.completed,
            "skipped": counters.skipped_complete,
            "partial": counters.partial,
            "missing": counters.missing,
            "report_path": str(report_path),
            "run_status": run_status.value,
        },
        envelope_status="error" if aborted else "ok",
        selectors={"anio": anio, "torneo": torneo, "equipo": equipo},
        data_root=_data_root(settings),
    )


def run_squads_step(
    ctx: typer.Context,
    *,
    torneo: str | None,
    delay: float,
) -> StepOutcome:
    """Capture Player Stats squads. Does not emit an envelope or exit."""
    from lpf.scraping.capture.player_stats import SquadsCaptureError, parse_torneo_year
    from lpf.scraping.capture.squads import SquadsRunResult, run_squads_ingest
    from lpf.scraping.discover.browser import DiscoveryBrowserError

    try:
        parse_torneo_year(torneo)
    except ValueError as exc:
        emit_progress(str(exc))
        return StepOutcome(exit_code=2, emit_envelope=False, envelope_status="error")

    settings = _settings(ctx, torneo=torneo, delay=delay)
    try:
        settings.load_competition_rules()
    except FileNotFoundError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=1,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

    _abort_event.clear()
    _install_sigint_handler()
    started_at = datetime.now(UTC)
    aborted = False
    result = SquadsRunResult()
    try:
        result = run_squads_ingest(
            settings.data_dir,
            settings.load_competition_rules(),
            torneo=torneo,
            delay=settings.delay,
            progress=emit_progress,
        )
    except KeyboardInterrupt:
        aborted = True
        emit_progress("Abortando… (Ctrl+C)")
    except DiscoveryBrowserError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=3,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )
    except SquadsCaptureError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=3,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

    aborted = aborted or _abort_event.is_set()
    written = result.years_written
    failed = result.years_failed
    success = bool(written)
    errors = [
        f"FAIL squads {item.year}: {item.error}" if item.error else f"FAIL squads {item.year}"
        for item in result.year_results
        if item.status != "written"
    ]
    if not errors and failed:
        errors = [f"FAIL squads {year}" for year in failed]
    run_status = _support_run_status(
        ok=success, had_failures=bool(failed), aborted=aborted
    )
    return _finish_support_command(
        settings,
        kind="squads",
        torneo=torneo,
        run_status=run_status,
        result_body={
            "years_written": written,
            "years_failed": failed,
            "files": result.files,
            "squad_count": result.squad_count,
            "person_count": result.person_count,
        },
        counts={
            "years_written": written,
            "years_failed": failed,
            "squad_count": result.squad_count,
            "person_count": result.person_count,
        },
        errors=errors,
        started_at=started_at,
        aborted=aborted,
        success=success,
    )


def run_crests_step(
    ctx: typer.Context,
    *,
    torneo: str | None,
    delay: float,
    refresh: bool,
) -> StepOutcome:
    """Download club crests. Does not emit an envelope or exit."""
    from lpf.scraping.capture.crests import CrestsRunResult, run_crests_ingest
    from lpf.scraping.capture.player_stats import CrestsCaptureError, parse_torneo_year
    from lpf.scraping.discover.browser import DiscoveryBrowserError

    try:
        parse_torneo_year(torneo)
    except ValueError as exc:
        emit_progress(str(exc))
        return StepOutcome(exit_code=2, emit_envelope=False, envelope_status="error")

    settings = _settings(ctx, torneo=torneo, delay=delay)
    try:
        settings.load_competition_rules()
    except FileNotFoundError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=1,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

    _abort_event.clear()
    _install_sigint_handler()
    started_at = datetime.now(UTC)
    aborted = False
    result = CrestsRunResult()
    try:
        result = run_crests_ingest(
            settings.data_dir,
            settings.load_competition_rules(),
            torneo=torneo,
            delay=settings.delay,
            refresh=refresh,
            progress=emit_progress,
        )
    except KeyboardInterrupt:
        aborted = True
        emit_progress("Abortando… (Ctrl+C)")
    except DiscoveryBrowserError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=3,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )
    except CrestsCaptureError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=3,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

    aborted = aborted or _abort_event.is_set()
    success = bool(result.written or result.skipped)
    had_failures = bool(result.failed or result.missing)
    errors: list[str] = []
    if result.failed:
        errors.append(f"failed crests: {result.failed}")
    if result.missing:
        errors.append(f"missing crests: {result.missing}")
    run_status = _support_run_status(
        ok=success, had_failures=had_failures, aborted=aborted
    )
    return _finish_support_command(
        settings,
        kind="crests",
        torneo=torneo,
        run_status=run_status,
        result_body={
            "written": result.written,
            "skipped": result.skipped,
            "failed": result.failed,
            "missing": result.missing,
            "years_visited": result.years_visited,
            "files": result.files,
        },
        counts={
            "written": result.written,
            "skipped": result.skipped,
            "failed": result.failed,
            "missing": result.missing,
            "years_visited": result.years_visited,
        },
        errors=errors,
        started_at=started_at,
        aborted=aborted,
        success=success,
    )


def run_birthdays_step(
    ctx: typer.Context,
    *,
    torneo: str | None,
    equipo: list[str] | None,
    workers: int,
    delay: float,
) -> StepOutcome:
    """Merge club dateOfBirth into planteles. Does not emit an envelope or exit."""
    from lpf.scraping.capture.birthdays import BirthdaysRunResult, run_birthdays_ingest
    from lpf.scraping.capture.player_stats import BirthdaysCaptureError, parse_torneo_year
    from lpf.scraping.discover.browser import DiscoveryBrowserError

    try:
        parse_torneo_year(torneo)
    except ValueError as exc:
        emit_progress(str(exc))
        return StepOutcome(exit_code=2, emit_envelope=False, envelope_status="error")

    settings = _settings(
        ctx, torneo=torneo, equipo=equipo, workers=workers, delay=delay
    )
    try:
        settings.load_competition_rules()
    except FileNotFoundError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=1,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

    _abort_event.clear()
    _install_sigint_handler()
    started_at = datetime.now(UTC)
    aborted = False
    result = BirthdaysRunResult()
    try:
        result = run_birthdays_ingest(
            settings.data_dir,
            settings.load_competition_rules(),
            torneo=torneo,
            team_filter=settings.team_filter,
            workers=settings.workers,
            delay=settings.delay,
            progress=emit_progress,
            abort=_abort_event,
        )
    except KeyboardInterrupt:
        aborted = True
        emit_progress("Abortando… (Ctrl+C)")
    except DiscoveryBrowserError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=3,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )
    except BirthdaysCaptureError as exc:
        emit_progress(str(exc))
        return StepOutcome(
            exit_code=3,
            emit_envelope=False,
            envelope_status="error",
            data_root=_data_root(settings),
        )

    aborted = aborted or _abort_event.is_set()
    written = result.years_written
    failed = result.years_failed
    success = bool(written)
    errors = [
        f"FAIL birthdays {item.year}: {item.error}"
        if item.error
        else f"FAIL birthdays {item.year}"
        for item in result.year_results
        if item.status != "written"
    ]
    if not errors and failed:
        errors = [f"FAIL birthdays {year}" for year in failed]
    emit_progress(
        f"birthdays with_dob={result.with_dob} without_dob={result.without_dob} "
        f"clubs_failed={result.clubs_failed}"
    )
    run_status = _support_run_status(
        ok=success, had_failures=bool(failed), aborted=aborted
    )
    return _finish_support_command(
        settings,
        kind="birthdays",
        torneo=torneo,
        run_status=run_status,
        result_body={
            "years_written": written,
            "years_failed": failed,
            "files": result.files,
            "clubs_ok": result.clubs_ok,
            "clubs_failed": result.clubs_failed,
            "with_dob": result.with_dob,
            "without_dob": result.without_dob,
            "workers": settings.workers,
        },
        counts={
            "years_written": written,
            "years_failed": failed,
            "clubs_ok": result.clubs_ok,
            "clubs_failed": result.clubs_failed,
            "with_dob": result.with_dob,
            "without_dob": result.without_dob,
            "workers": settings.workers,
        },
        errors=errors,
        started_at=started_at,
        aborted=aborted,
        success=success,
        selectors={"torneo": torneo, "equipo": equipo},
    )


def run_full_pipeline(
    ctx: typer.Context,
    *,
    torneo: str | None,
    equipo: list[str] | None,
    workers: int,
    delay: float,
    refresh: bool,
    anio: int | None = None,
    season_slug: str | None = None,
) -> tuple[StepOutcome, dict[str, Any]]:
    """Run events → squads → birthdays → crests; stop on the first nonzero exit."""
    settings = _settings(
        ctx, torneo=season_slug, equipo=equipo, workers=workers, delay=delay
    )
    data_root = _data_root(settings)
    selectors = {"anio": anio, "torneo": torneo, "equipo": equipo}
    steps: dict[str, Any] = {}
    sequence: list[tuple[str, Any]] = [
        (
            "events",
            lambda: run_events_step(
                ctx,
                torneo=torneo,
                equipo=equipo,
                match_url=None,
                workers=workers,
                delay=delay,
                anio=anio,
                season_slug=season_slug,
            ),
        ),
        ("squads", lambda: run_squads_step(ctx, torneo=season_slug, delay=delay)),
        (
            "birthdays",
            lambda: run_birthdays_step(
                ctx, torneo=season_slug, equipo=equipo, workers=workers, delay=delay
            ),
        ),
        (
            "crests",
            lambda: run_crests_step(
                ctx, torneo=season_slug, delay=delay, refresh=refresh
            ),
        ),
    ]
    for name, runner in sequence:
        emit_progress(f"full: {name}")
        outcome = runner()
        steps[name] = _step_entry(outcome)
        if outcome.exit_code != 0:
            return (
                StepOutcome(
                    exit_code=outcome.exit_code,
                    result={"stopped_at": name, "steps": steps},
                    envelope_status="error",
                    selectors=selectors,
                    data_root=data_root,
                ),
                steps,
            )
    return (
        StepOutcome(
            exit_code=0,
            result={"stopped_at": None, "steps": steps},
            envelope_status="ok",
            selectors=selectors,
            data_root=data_root,
        ),
        steps,
    )


def register_scrape_commands(scrape_app: typer.Typer) -> None:
    """Attach discover / events / status / squads / crests / birthdays / migrate / full."""

    @scrape_app.command("discover")
    def discover(
        ctx: typer.Context,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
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

        season_slug, torneo = _season_slug_and_phase(anio, torneo)
        settings = _settings(ctx, torneo=season_slug, equipo=equipo)
        catalog = open_catalog(settings)
        run_record = catalog.start_run(
            workers=1,
            season_filter=season_slug,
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
                season_filter=season_slug,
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
                selectors={"anio": anio, "torneo": torneo, "equipo": equipo},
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

    @scrape_app.command("events")
    def events(
        ctx: typer.Context,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        equipo: Annotated[
            list[str] | None,
            typer.Option("--equipo", help="Team slug (repeatable)"),
        ] = None,
        match_url: Annotated[str | None, typer.Option("--match-url")] = None,
        workers: Annotated[int, typer.Option("--workers")] = 2,
        delay: Annotated[float, typer.Option("--delay")] = 2.0,
    ) -> None:
        """Capture match-event coverage gaps incrementally."""
        season_slug, torneo = _season_slug_and_phase(anio, torneo)
        outcome = run_events_step(
            ctx,
            torneo=torneo,
            equipo=equipo,
            match_url=match_url,
            workers=workers,
            delay=delay,
            anio=anio,
            season_slug=season_slug,
        )
        _emit_outcome(ctx, "scrape events", outcome)
        raise typer.Exit(code=outcome.exit_code)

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

    @scrape_app.command("squads")
    def squads(
        ctx: typer.Context,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        delay: Annotated[float, typer.Option("--delay")] = 2.0,
    ) -> None:
        """Capture Player Stats squads feeds into players/players_{year}.json."""
        outcome = run_squads_step(ctx, torneo=torneo, delay=delay)
        _emit_outcome(ctx, "scrape squads", outcome)
        raise typer.Exit(code=outcome.exit_code)

    @scrape_app.command("crests")
    def crests(
        ctx: typer.Context,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        delay: Annotated[float, typer.Option("--delay")] = 2.0,
        refresh: Annotated[bool, typer.Option("--refresh")] = False,
    ) -> None:
        """Download club crests from Player Stats into crests/{slug}.{ext}."""
        outcome = run_crests_step(ctx, torneo=torneo, delay=delay, refresh=refresh)
        _emit_outcome(ctx, "scrape crests", outcome)
        raise typer.Exit(code=outcome.exit_code)

    @scrape_app.command("birthdays")
    def birthdays(
        ctx: typer.Context,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        equipo: Annotated[
            list[str] | None,
            typer.Option("--equipo", help="Team slug (repeatable)"),
        ] = None,
        workers: Annotated[int, typer.Option("--workers")] = 2,
        delay: Annotated[float, typer.Option("--delay")] = 2.0,
    ) -> None:
        """Enrich players_{year}.json with dateOfBirth from club Teams feeds."""
        outcome = run_birthdays_step(
            ctx, torneo=torneo, equipo=equipo, workers=workers, delay=delay
        )
        _emit_outcome(ctx, "scrape birthdays", outcome)
        raise typer.Exit(code=outcome.exit_code)

    @scrape_app.command("migrate")
    def migrate(ctx: typer.Context) -> None:
        """Move stored matches into the year and matchday tree."""
        from lpf.scraping.store.migrate_layout import migrate_data_root

        settings = _settings(ctx, torneo=None)
        report = migrate_data_root(settings.data_dir)
        typer.echo(
            f"moved={report.moved} skipped={report.skipped_existing} failed={len(report.failed)}"
        )

    @scrape_app.command("full")
    def full(
        ctx: typer.Context,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        equipo: Annotated[
            list[str] | None,
            typer.Option("--equipo", help="Team slug (repeatable)"),
        ] = None,
        workers: Annotated[int, typer.Option("--workers")] = 2,
        delay: Annotated[float, typer.Option("--delay")] = 2.0,
        refresh: Annotated[bool, typer.Option("--refresh")] = False,
    ) -> None:
        """Run events, then squads, birthdays and crests; stop on the first failure."""
        season_slug, torneo = _season_slug_and_phase(anio, torneo)
        outcome, _steps = run_full_pipeline(
            ctx,
            torneo=torneo,
            equipo=equipo,
            workers=workers,
            delay=delay,
            refresh=refresh,
            anio=anio,
            season_slug=season_slug,
        )
        _emit_outcome(ctx, "scrape full", outcome)
        raise typer.Exit(code=outcome.exit_code)

