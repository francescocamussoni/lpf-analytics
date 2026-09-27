"""Capture club ``soccerdata/squads`` feeds and merge ``dateOfBirth`` into planteles.

Support ingest (not event-by-event). Requires ``players_{year}.json`` from
``scrape squads``. Does not open per-player pages.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from lpf.core.paths import players_file
from lpf.scraping.capture.player_stats import (
    BirthdaysCaptureError,
    SeasonOption,
    filter_season_options,
    parse_torneo_year,
    player_stats_url_from_links,
    teams_season_url,
)
from lpf.scraping.capture.squads import (
    is_squads_response_url,
    parse_squads_response,
    read_season_options,
)
from lpf.scraping.discover.browser import SCORESWAY_BASE
from lpf.scraping.domain.names import slugify_team
from lpf.scraping.settings import CompetitionRules
from lpf.scraping.store.players_layout import (
    choose_richest_squads,
    coverage_counts,
    extract_birthday_index,
    load_players_year,
    persist_birthdays_year,
    persist_club_squad_raw,
)

ProgressFn = Callable[[str], None]
FetchClubFn = Callable[["ClubRef"], dict[str, Any] | None]

_CLUB_PATH = re.compile(
    r"/soccer/[^/]+/(?P<tid>[a-z0-9]+)/teams/(?P<slug>[^/]+)/(?P<cid>[^/?#]+)"
    r"(?:/|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ClubRef:
    """One club card on the Teams tab."""

    contestant_id: str
    club_slug: str
    href: str


@dataclass
class BirthdaysYearResult:
    year: int
    status: str
    clubs_ok: int = 0
    clubs_failed: int = 0
    with_dob: int = 0
    without_dob: int = 0
    error: str | None = None


@dataclass
class BirthdaysRunResult:
    years_written: list[int] = field(default_factory=list)
    years_failed: list[int] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    clubs_ok: int = 0
    clubs_failed: int = 0
    with_dob: int = 0
    without_dob: int = 0
    year_results: list[BirthdaysYearResult] = field(default_factory=list)


def effective_workers(workers: int) -> int:
    """Clamp requested workers to the match-ingest cap (research R7)."""
    return max(1, min(4, int(workers)))


def club_refs_from_hrefs(hrefs: list[str]) -> list[ClubRef]:
    """Deduplicate club ficha URLs by contestant id."""
    seen: set[str] = set()
    refs: list[ClubRef] = []
    for raw in hrefs:
        text = str(raw or "").strip()
        if not text:
            continue
        match = _CLUB_PATH.search(text)
        if not match:
            continue
        contestant_id = match.group("cid")
        if contestant_id in seen:
            continue
        seen.add(contestant_id)
        href = text if text.startswith("http") else urljoin(f"{SCORESWAY_BASE}/", text.lstrip("/"))
        refs.append(
            ClubRef(
                contestant_id=contestant_id,
                club_slug=match.group("slug"),
                href=href,
            )
        )
    return refs


def club_matches_equipo(ref: ClubRef, team_filter: list[str] | None) -> bool:
    """Return True when *ref* is in the optional ``--equipo`` set."""
    if not team_filter:
        return True
    wanted = {slugify_team(item) for item in team_filter}
    candidates = {
        slugify_team(ref.club_slug.replace("-", " ")),
        slugify_team(ref.club_slug),
        ref.club_slug,
    }
    if ref.club_slug.startswith("ca-"):
        candidates.add(ref.club_slug[3:])
        candidates.add(slugify_team(ref.club_slug[3:]))
    return bool(wanted & candidates)


def read_club_refs(page: Any) -> list[ClubRef]:
    raw = page.eval_on_selector_all(
        "a[href]",
        "els => els.map(e => e.href || e.getAttribute('href') || '')",
    )
    return club_refs_from_hrefs(list(raw or []))


def capture_club_payloads_from_page(page: Any, href: str, *, timeout_ms: int = 45_000) -> list[dict[str, Any]]:
    """Navigate a club ficha and collect ``soccerdata/squads`` bodies."""
    captured: list[dict[str, Any]] = []

    def on_response(response: Any) -> None:
        url = str(getattr(response, "url", "") or "")
        if not is_squads_response_url(url):
            return
        status = int(getattr(response, "status", 200) or 0)
        if status >= 400:
            return
        payload = parse_squads_response(response)
        if payload is not None:
            captured.append(payload)

    if hasattr(page, "on"):
        page.on("response", on_response)
    goto = getattr(page, "goto", None)
    if callable(goto):
        goto(href, wait_until="domcontentloaded", timeout=60_000)
    wait_for = getattr(page, "wait_for_response", None)
    if callable(wait_for) and not captured:
        try:
            response = wait_for(
                lambda resp: is_squads_response_url(str(getattr(resp, "url", "") or ""))
                and int(getattr(resp, "status", 200) or 0) < 400,
                timeout=timeout_ms,
            )
            payload = parse_squads_response(response)
            if payload is not None:
                captured.append(payload)
        except Exception:  # noqa: BLE001, S110 — wait_for timeout is not fatal
            pass
    wait = getattr(page, "wait_for_timeout", None)
    if callable(wait) and not captured:
        wait(8_000)
    return captured


def fetch_club_squads_live(href: str, *, headless: bool = True) -> dict[str, Any] | None:
    """Open one club ficha in its own browser context (worker-safe)."""
    from playwright.sync_api import sync_playwright

    from lpf.scraping.discover.browser import DEFAULT_USER_AGENT

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(channel="chrome", headless=headless)
            except Exception:  # noqa: BLE001 — Chrome channel may be missing
                browser = playwright.chromium.launch(headless=headless)
            context = browser.new_context(
                locale="en-GB",
                user_agent=DEFAULT_USER_AGENT,
            )
            page = context.new_page()
            try:
                payloads = capture_club_payloads_from_page(page, href)
            finally:
                context.close()
                browser.close()
    except Exception:  # noqa: BLE001 — one club must not abort the year
        return None
    return choose_richest_squads(payloads)


def _merge_dates(payloads_by_club: list[tuple[ClubRef, dict[str, Any]]]) -> dict[str, str]:
    """First valid date wins; merge in contestant-id order (worker-independent)."""
    index: dict[str, str] = {}
    for _ref, payload in sorted(payloads_by_club, key=lambda item: item[0].contestant_id):
        for person_id, dob in extract_birthday_index(payload).items():
            index.setdefault(person_id, dob)
    return index


def _fetch_clubs_parallel(
    refs: list[ClubRef],
    fetch_club: FetchClubFn,
    *,
    workers: int,
    delay: float,
    progress: ProgressFn,
    abort: threading.Event | None = None,
) -> tuple[list[tuple[ClubRef, dict[str, Any]]], list[ClubRef]]:
    ok: list[tuple[ClubRef, dict[str, Any]]] = []
    failed: list[ClubRef] = []
    limiter_lock = threading.Lock()
    last_start = 0.0

    def _work(ref: ClubRef) -> tuple[ClubRef, dict[str, Any] | None]:
        if abort is not None and abort.is_set():
            return ref, None
        nonlocal last_start
        if delay > 0:
            with limiter_lock:
                now = time.monotonic()
                wait_for = delay - (now - last_start)
                if wait_for > 0:
                    time.sleep(wait_for)
                last_start = time.monotonic()
        progress(f"FETCH club {ref.club_slug}")
        try:
            payload = fetch_club(ref)
        except Exception:  # noqa: BLE001 — isolate club
            payload = None
        return ref, payload

    pool_size = min(effective_workers(workers), max(1, len(refs)))
    with ThreadPoolExecutor(max_workers=pool_size) as pool:
        futures = {pool.submit(_work, ref): ref for ref in refs}
        for future in as_completed(futures):
            if abort is not None and abort.is_set():
                for pending in futures:
                    pending.cancel()
                break
            ref = futures[future]
            try:
                club, payload = future.result()
            except Exception:  # noqa: BLE001
                failed.append(ref)
                progress(f"FAIL club {ref.club_slug}: worker error")
                continue
            if payload is None:
                failed.append(club)
                progress(f"FAIL club {club.club_slug}: squads feed missing or invalid")
            else:
                ok.append((club, payload))
                progress(f"OK club {club.club_slug}")
    return ok, failed


def process_birthdays_year(
    data_root: Path,
    option: SeasonOption,
    clubs: list[ClubRef],
    fetch_club: FetchClubFn,
    *,
    workers: int = 2,
    delay: float = 0.0,
    progress: ProgressFn | None = None,
    abort: threading.Event | None = None,
) -> BirthdaysYearResult:
    """Merge club dates into an existing plantel file for one year."""
    emit = progress or (lambda _msg: None)
    year = option.year
    if not players_file(data_root, year).is_file():
        emit(f"FAIL birthdays {year}: no plantel")
        return BirthdaysYearResult(year=year, status="failed", error="no plantel")
    plantel = load_players_year(data_root, year)
    if plantel is None:
        emit(f"FAIL birthdays {year}: plantel illegible")
        return BirthdaysYearResult(year=year, status="failed", error="plantel illegible")

    if not clubs:
        emit(f"FAIL birthdays {year}: no club fichas")
        return BirthdaysYearResult(year=year, status="failed", error="no club fichas")

    ok, failed = _fetch_clubs_parallel(
        clubs,
        fetch_club,
        workers=workers,
        delay=delay,
        progress=emit,
        abort=abort,
    )
    if abort is not None and abort.is_set():
        return BirthdaysYearResult(year=year, status="failed", error="aborted")

    for club, payload in ok:
        persist_club_squad_raw(data_root, year, club.contestant_id, payload)

    dates = _merge_dates(ok)
    status = persist_birthdays_year(data_root, year, plantel, dates)
    if status != "written":
        emit(f"FAIL birthdays {year}: no usable dateOfBirth")
        return BirthdaysYearResult(
            year=year,
            status="failed",
            clubs_ok=len(ok),
            clubs_failed=len(failed),
            error="no usable dateOfBirth",
        )

    enriched = load_players_year(data_root, year) or plantel
    counts = coverage_counts(enriched)
    emit(
        f"OK birthdays {year} ({counts.with_dob} with dob / {counts.without_dob} missing)"
    )
    return BirthdaysYearResult(
        year=year,
        status="written",
        clubs_ok=len(ok),
        clubs_failed=len(failed),
        with_dob=counts.with_dob,
        without_dob=counts.without_dob,
    )


def capture_birthdays_from_page(
    page: Any,
    data_root: Path,
    options: list[SeasonOption],
    *,
    team_filter: list[str] | None = None,
    workers: int = 2,
    delay: float = 0.0,
    progress: ProgressFn | None = None,
    fetch_club: FetchClubFn | None = None,
    clubs_for_year: Callable[[SeasonOption], list[ClubRef]] | None = None,
    abort: threading.Event | None = None,
) -> BirthdaysRunResult:
    """Walk Season options using *page* (or injected club lists / fetch)."""
    result = BirthdaysRunResult()
    emit = progress or (lambda _msg: None)

    def _default_fetch(ref: ClubRef) -> dict[str, Any] | None:
        payloads = capture_club_payloads_from_page(page, ref.href)
        return choose_richest_squads(payloads)

    if fetch_club is None:
        club_fetch = _default_fetch
        workers = 1
    else:
        club_fetch = fetch_club

    for index, option in enumerate(options):
        emit(f"FETCH birthdays {option.year}")
        if abort is not None and abort.is_set():
            break
        if not players_file(data_root, option.year).is_file():
            emit(f"FAIL birthdays {option.year}: no plantel")
            year_result = BirthdaysYearResult(
                year=option.year, status="failed", error="no plantel"
            )
            result.year_results.append(year_result)
            result.years_failed.append(option.year)
            continue
        if clubs_for_year is not None:
            refs = clubs_for_year(option)
        else:
            teams_url = teams_season_url(option)
            if teams_url:
                goto = getattr(page, "goto", None)
                if callable(goto):
                    goto(teams_url, wait_until="domcontentloaded", timeout=60_000)
                wait = getattr(page, "wait_for_timeout", None)
                if callable(wait):
                    wait(2_000)
            refs = read_club_refs(page)
        refs = [ref for ref in refs if club_matches_equipo(ref, team_filter)]
        year_result = process_birthdays_year(
            data_root,
            option,
            refs,
            club_fetch,
            workers=workers,
            delay=delay,
            progress=emit,
            abort=abort,
        )
        result.year_results.append(year_result)
        result.clubs_ok += year_result.clubs_ok
        result.clubs_failed += year_result.clubs_failed
        result.with_dob += year_result.with_dob
        result.without_dob += year_result.without_dob
        if year_result.status == "written":
            result.years_written.append(option.year)
            result.files.append(str(players_file(data_root, option.year)))
        else:
            result.years_failed.append(option.year)
        if delay > 0 and index < len(options) - 1:
            time.sleep(delay)
    return result


def run_birthdays_ingest(
    data_root: Path,
    rules: CompetitionRules,
    *,
    torneo: str | None = None,
    team_filter: list[str] | None = None,
    workers: int = 2,
    delay: float = 2.0,
    headless: bool = True,
    progress: ProgressFn | None = None,
    page: Any | None = None,
    fetch_club: FetchClubFn | None = None,
    clubs_for_year: Callable[[SeasonOption], list[ClubRef]] | None = None,
    abort: threading.Event | None = None,
) -> BirthdaysRunResult:
    """Discover Teams editions and merge club ``dateOfBirth`` into planteles."""
    year_filter = parse_torneo_year(torneo)

    def _live_fetch(ref: ClubRef) -> dict[str, Any] | None:
        return fetch_club_squads_live(ref.href, headless=headless)

    if page is not None:
        options = filter_season_options(read_season_options(page), year_filter)
        return capture_birthdays_from_page(
            page,
            data_root,
            options,
            team_filter=team_filter,
            workers=workers,
            delay=delay,
            progress=progress,
            fetch_club=fetch_club,
            clubs_for_year=clubs_for_year,
            abort=abort,
        )

    from lpf.scraping.discover.browser import (
        COMPETITIONS_URL,
        DiscoveryBrowserError,
        collect_soccer_links,
        discovery_session,
        goto_and_wait,
    )

    try:
        with discovery_session(headless=headless) as (_, __, live_page):
            goto_and_wait(live_page, COMPETITIONS_URL)
            hrefs = collect_soccer_links(live_page)
            stats_url = player_stats_url_from_links(hrefs, rules)
            if not stats_url:
                raise BirthdaysCaptureError(
                    "No se encontró una página Player Stats allowlisted de Liga Profesional"
                )
            goto_and_wait(live_page, stats_url)
            options = filter_season_options(read_season_options(live_page), year_filter)
            return capture_birthdays_from_page(
                live_page,
                data_root,
                options,
                team_filter=team_filter,
                workers=workers,
                delay=delay,
                progress=progress,
                fetch_club=fetch_club or _live_fetch,
                clubs_for_year=clubs_for_year,
                abort=abort,
            )
    except DiscoveryBrowserError:
        raise
    except BirthdaysCaptureError:
        raise
    except Exception as exc:
        raise BirthdaysCaptureError(
            f"No se pudo capturar fechas de nacimiento: {exc}"
        ) from exc
