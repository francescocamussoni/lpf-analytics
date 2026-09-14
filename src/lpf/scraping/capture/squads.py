"""Capture ``soccerdata/squads`` from Scoresway Player Stats."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lpf.scraping.capture.player_stats import (
    SEASON_SELECT_CSS,
    SeasonOption,
    SquadsCaptureError,
    filter_season_options,
    parse_torneo_year,
    player_stats_url_from_links,
    season_options_from_select,
    season_page_url,
)
from lpf.scraping.discover.browser import (
    collect_soccer_links,
    discovery_session,
    goto_and_wait,
)
from lpf.scraping.settings import CompetitionRules
from lpf.scraping.store.players_layout import (
    parse_squads_payload,
    persist_squads_year,
    squad_counts,
)

SQUADS_PATH_FRAGMENT = "soccerdata/squads"
ProgressFn = Callable[[str], None]
FetchFn = Callable[[SeasonOption], dict[str, Any] | None]


@dataclass
class SquadsYearResult:
    year: int
    status: str
    squad_count: int = 0
    person_count: int = 0
    error: str | None = None


@dataclass
class SquadsRunResult:
    years_written: list[int] = field(default_factory=list)
    years_failed: list[int] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    squad_count: int = 0
    person_count: int = 0
    year_results: list[SquadsYearResult] = field(default_factory=list)


def is_squads_response_url(url: str) -> bool:
    return SQUADS_PATH_FRAGMENT in url


def _response_text(response: Any) -> str | dict[str, Any] | None:
    try:
        body = response.json()
        if isinstance(body, dict):
            return body
    except (TypeError, ValueError, AttributeError):
        pass
    try:
        return str(response.text())
    except (TypeError, AttributeError):
        return None


def parse_squads_response(response: Any) -> dict[str, Any] | None:
    raw = _response_text(response)
    if raw is None:
        return None
    try:
        if isinstance(raw, dict):
            return parse_squads_payload(raw)
        return parse_squads_payload(raw)
    except ValueError:
        return None


def _select_season(page: Any, option: SeasonOption) -> None:
    """Open the Season edition without using the Competition ``<select>``.

    Scoresway hides native selects behind ``js-selectNative``. Playwright's
    ``locator("select")`` hits ``aria-labelledby="compselect"`` first, so we
    navigate to the option ``value`` (a Player Stats path) when present.
    """
    href = season_page_url(option)
    if href and callable(getattr(page, "goto", None)):
        goto_and_wait(page, href, settle_ms=2_000)
        return

    selector = SEASON_SELECT_CSS
    try:
        page.select_option(selector, label=option.label, force=True)
        return
    except TypeError:
        pass
    try:
        page.select_option(selector, option.label)
        return
    except Exception:  # noqa: BLE001 — page contract is duck-typed for tests
        if option.value:
            try:
                page.select_option(selector, value=option.value, force=True)
            except TypeError:
                try:
                    page.select_option(selector, value=option.value)
                except Exception:  # noqa: BLE001
                    pass


def _squads_response_ok(response: Any) -> bool:
    url = str(getattr(response, "url", "") or "")
    if not is_squads_response_url(url):
        return False
    status = int(getattr(response, "status", 200) or 0)
    return status < 400


def fetch_squads_for_option(
    page: Any,
    option: SeasonOption,
    *,
    settle_ms: int = 500,
    timeout_ms: int = 45_000,
) -> dict[str, Any] | None:
    """Navigate to a Season edition and return the intercepted ``squads`` payload.

    The Opta widget can fire ``soccerdata/squads`` several seconds after
    ``domcontentloaded`` (seen on 2025 after a successful 2026 capture).
    """
    captured: list[dict[str, Any]] = []

    def on_response(response: Any) -> None:
        if not _squads_response_ok(response):
            return
        payload = parse_squads_response(response)
        if payload is not None:
            captured.append(payload)

    if hasattr(page, "on"):
        page.on("response", on_response)

    href = season_page_url(option)
    goto = getattr(page, "goto", None)
    if href and callable(goto):
        goto(href, wait_until="domcontentloaded", timeout=60_000)
        if captured:
            return captured[-1]
        wait_for = getattr(page, "wait_for_response", None)
        if callable(wait_for):
            try:
                response = wait_for(_squads_response_ok, timeout=timeout_ms)
                payload = parse_squads_response(response)
                if payload is not None:
                    return payload
            except Exception:  # noqa: BLE001 — year isolation; fall through
                pass
        wait = getattr(page, "wait_for_timeout", None)
        if callable(wait) and not captured:
            wait(max(settle_ms, 8_000))
        return captured[-1] if captured else None

    _select_season(page, option)
    wait = getattr(page, "wait_for_timeout", None)
    if callable(wait):
        wait(settle_ms)
    return captured[-1] if captured else None


def read_season_options(page: Any) -> list[SeasonOption]:
    raw = page.eval_on_selector_all(
        "select option",
        "els => els.map(e => ({text: (e.innerText || e.textContent || '').trim(), value: e.value}))",
    )
    return season_options_from_select(list(raw or []))


def run_squads_year_loop(
    data_root: Path,
    options: list[SeasonOption],
    fetch_payload: FetchFn,
    *,
    delay: float = 0.0,
    progress: ProgressFn | None = None,
) -> SquadsRunResult:
    """Persist one squads file per Season option using *fetch_payload*."""
    result = SquadsRunResult()
    emit = progress or (lambda _msg: None)
    for index, option in enumerate(options):
        emit(f"FETCH squads {option.year}")
        try:
            payload = fetch_payload(option)
        except Exception as exc:  # noqa: BLE001 — year isolation
            payload = None
            error = str(exc)
        else:
            error = None
        status = persist_squads_year(data_root, option.year, payload)
        year_result = SquadsYearResult(year=option.year, status=status, error=error)
        if status == "written" and payload is not None:
            n_squad, n_person = squad_counts(payload)
            year_result.squad_count = n_squad
            year_result.person_count = n_person
            result.years_written.append(option.year)
            result.files.append(str(data_root / "players" / f"players_{option.year}.json"))
            result.squad_count += n_squad
            result.person_count += n_person
            emit(f"OK squads {option.year} ({n_squad} clubs)")
        else:
            result.years_failed.append(option.year)
            if year_result.error is None:
                year_result.error = "squads feed missing or invalid"
            emit(f"FAIL squads {option.year}: {year_result.error}")
        result.year_results.append(year_result)
        if delay > 0 and index < len(options) - 1:
            time.sleep(delay)
    return result


def capture_squads_from_page(
    page: Any,
    data_root: Path,
    *,
    year_filter: int | None = None,
    delay: float = 0.0,
    progress: ProgressFn | None = None,
) -> SquadsRunResult:
    options = filter_season_options(read_season_options(page), year_filter)
    return run_squads_year_loop(
        data_root,
        options,
        lambda option: fetch_squads_for_option(page, option),
        delay=delay,
        progress=progress,
    )


def run_squads_ingest(
    data_root: Path,
    rules: CompetitionRules,
    *,
    torneo: str | None = None,
    delay: float = 2.0,
    headless: bool = True,
    progress: ProgressFn | None = None,
    page: Any | None = None,
) -> SquadsRunResult:
    """Discover Player Stats, walk Season options, persist squad JSONP files."""
    year_filter = parse_torneo_year(torneo)
    if page is not None:
        return capture_squads_from_page(
            page,
            data_root,
            year_filter=year_filter,
            delay=delay,
            progress=progress,
        )

    from lpf.scraping.discover.browser import DiscoveryBrowserError

    try:
        with discovery_session(headless=headless) as (_, __, live_page):
            from lpf.scraping.discover.browser import COMPETITIONS_URL

            goto_and_wait(live_page, COMPETITIONS_URL)
            hrefs = collect_soccer_links(live_page)
            stats_url = player_stats_url_from_links(hrefs, rules)
            if not stats_url:
                raise SquadsCaptureError(
                    "No se encontró una página Player Stats allowlisted de Liga Profesional"
                )
            goto_and_wait(live_page, stats_url)
            return capture_squads_from_page(
                live_page,
                data_root,
                year_filter=year_filter,
                delay=delay,
                progress=progress,
            )
    except DiscoveryBrowserError:
        raise
    except SquadsCaptureError:
        raise
    except Exception as exc:
        raise SquadsCaptureError(f"No se pudo capturar planteles: {exc}") from exc
