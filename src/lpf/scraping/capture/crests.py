"""Capture club crest images for every squad contestant.

The Player Stats ranking HTML only lists clubs that appear in the visible
table (~10–16 badges). The squads feed has the full Liga Profesional roster
(~30). Prefer contestant ids from ``players_{year}.json`` (or a live
``soccerdata/squads`` intercept) and download Opta team PNGs. HTML parsing
is a fallback when no squads payload is available.

Support ingest: does not write ``players/`` or ``events/``. Images are badge
bytes, never a page screenshot.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from lpf.core.paths import players_file
from lpf.scraping.capture.player_stats import (
    CrestsCaptureError,
    SeasonOption,
    filter_season_options,
    parse_torneo_year,
    player_stats_url_from_links,
    season_page_url,
    teams_url_from_player_stats_url,
)
from lpf.scraping.capture.squads import (
    _select_season,
    fetch_squads_for_option,
    read_season_options,
)
from lpf.scraping.discover.browser import (
    collect_soccer_links,
    discovery_session,
    goto_and_wait,
)
from lpf.scraping.domain.names import TeamSlugRegistry
from lpf.scraping.settings import CompetitionRules
from lpf.scraping.store.crests_layout import (
    existing_crest_path,
    persist_crest,
)
from lpf.scraping.store.players_layout import parse_squads_payload

ProgressFn = Callable[[str], None]
SquadsFn = Callable[[SeasonOption], dict[str, Any] | None]

OPTA_TEAM_CREST_URL = (
    "https://secure.cache.images.core.optasports.com/soccer/teams/150x150/{contestant_id}.png"
)

_TEAM_IMG_SELECTOR = (
    "img.Opta-Image-Team, img.Opta-Image-Team-Medium, img[class*='Opta-Image-Team']"
)
_CLUBS_PATH_ID = re.compile(r"/clubs/([^/]+)/", re.I)


def _wait_for_crest_dom(page: Any) -> None:
    wait_sel = getattr(page, "wait_for_selector", None)
    if callable(wait_sel):
        try:
            wait_sel(_TEAM_IMG_SELECTOR, timeout=25_000)
        except Exception:  # noqa: BLE001 — live widget timing varies
            pass
    wait = getattr(page, "wait_for_timeout", None)
    if callable(wait):
        wait(1_500)


@dataclass
class CrestCandidate:
    display_name: str
    image_url: str
    contestant_id: str | None = None
    season_year: int | None = None


@dataclass
class CrestsRunResult:
    written: int = 0
    skipped: int = 0
    failed: int = 0
    missing: int = 0
    years_visited: list[int] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    slugs_written: list[str] = field(default_factory=list)


def _class_tokens(class_attr: str) -> set[str]:
    return {token for token in class_attr.split() if token}


def is_team_crest_img(class_attr: str) -> bool:
    tokens = _class_tokens(class_attr)
    if "Opta-Image-Player" in tokens and "Opta-Image-Team" not in tokens:
        if "Opta-Image-Team-Medium" not in tokens:
            return False
    if "Opta-Image-Team-Medium" in tokens:
        return True
    return "Opta-Image-Team" in tokens and (
        "Opta-Image-Medium" in tokens or "Opta-Image-Team" in tokens
    )


def opta_crest_url(contestant_id: str) -> str:
    """Public Opta CDN badge for a Scoresway / Opta contestant id."""
    return OPTA_TEAM_CREST_URL.format(contestant_id=contestant_id.strip())


def _squad_display_name(squad: dict[str, Any]) -> str:
    for key in (
        "contestantName",
        "contestantClubName",
        "contestantOptaOfficialName",
        "contestantShortName",
    ):
        value = squad.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def candidates_from_squads_payload(
    payload: dict[str, Any],
    *,
    season_year: int | None = None,
) -> list[CrestCandidate]:
    """One crest candidate per squad contestant (full season roster)."""
    unique: list[CrestCandidate] = []
    seen: set[str] = set()
    squads = payload.get("squad")
    if not isinstance(squads, list):
        return unique
    for row in squads:
        if not isinstance(row, dict):
            continue
        contestant_id = str(row.get("contestantId") or "").strip()
        name = _squad_display_name(row)
        if not contestant_id or not name or contestant_id in seen:
            continue
        seen.add(contestant_id)
        unique.append(
            CrestCandidate(
                display_name=name,
                image_url=opta_crest_url(contestant_id),
                contestant_id=contestant_id,
                season_year=season_year,
            )
        )
    return unique


def load_local_squads(data_root: Path, year: int) -> dict[str, Any] | None:
    """Read a previously ingested squads file; never writes ``players/``."""
    paths = (
        players_file(data_root, year),
        data_root / "raw" / "squads" / f"players_{year}.json",
    )
    for path in paths:
        if not path.is_file():
            continue
        try:
            return parse_squads_payload(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
    return None


def contestant_id_from_attrs(attrs: dict[str, str], src: str) -> str | None:
    for key, value in attrs.items():
        if key.lower() in {"data-contestant-id", "data-contestantid"} and value.strip():
            return value.strip()
    match = _CLUBS_PATH_ID.search(src)
    if match:
        return match.group(1)
    return None


class _CrestHtmlParser(HTMLParser):
    def __init__(self, *, season_year: int | None) -> None:
        super().__init__(convert_charrefs=True)
        self.season_year = season_year
        self.candidates: list[CrestCandidate] = []
        self._pending: CrestCandidate | None = None
        self._in_team_span = False
        self._team_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        mapping = {key: (value or "") for key, value in attrs}
        if tag == "img":
            self._flush_pending()
            if not is_team_crest_img(mapping.get("class", "")):
                return
            src = mapping.get("src", "").strip()
            if not src:
                return
            alt = mapping.get("alt", "").strip()
            self._pending = CrestCandidate(
                display_name=alt,
                image_url=src,
                contestant_id=contestant_id_from_attrs(mapping, src),
                season_year=self.season_year,
            )
            return
        classes = _class_tokens(mapping.get("class", ""))
        if tag == "span" and "Opta-Team" in classes:
            self._in_team_span = True
            self._team_buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self._in_team_span:
            name = "".join(self._team_buf).strip()
            self._in_team_span = False
            self._team_buf = []
            if self._pending is not None and name:
                self._pending.display_name = name
            self._flush_pending()

    def handle_data(self, data: str) -> None:
        if self._in_team_span:
            self._team_buf.append(data)

    def close(self) -> None:
        self._flush_pending()
        super().close()

    def _flush_pending(self) -> None:
        pending = self._pending
        self._pending = None
        if pending is None or not pending.image_url:
            return
        if not pending.display_name.strip():
            return
        self.candidates.append(pending)


def extract_crest_candidates(
    html: str,
    *,
    season_year: int | None = None,
) -> list[CrestCandidate]:
    """Parse team-size crest ``img`` tags and club names from ranking HTML."""
    parser = _CrestHtmlParser(season_year=season_year)
    parser.feed(html)
    parser.close()
    unique: list[CrestCandidate] = []
    seen: set[tuple[str, str]] = set()
    for row in parser.candidates:
        key = (row.image_url, row.display_name)
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def _response_bytes(response: Any) -> bytes:
    body = getattr(response, "body", None)
    if callable(body):
        payload = body()
    else:
        payload = body
    if payload is None:
        return b""
    if isinstance(payload, bytes):
        return payload
    return bytes(payload)


def _response_content_type(response: Any) -> str | None:
    headers = getattr(response, "headers", None) or {}
    if not isinstance(headers, dict):
        return None
    for key, value in headers.items():
        if str(key).lower() == "content-type":
            return str(value)
    return None


def fetch_crest_bytes(page: Any, url: str) -> tuple[bytes, str | None]:
    """Download image bytes (browser request session). Not a screenshot."""
    request = getattr(page, "request", None)
    if request is None:
        return b"", None
    getter = getattr(request, "get", None)
    if not callable(getter):
        return b"", None
    response = getter(url)
    return _response_bytes(response), _response_content_type(response)


def _page_html(page: Any) -> str:
    content = getattr(page, "content", None)
    if callable(content):
        return str(content() or "")
    return ""


def _absolute_url(page: Any, src: str) -> str:
    if src.startswith("http://") or src.startswith("https://") or src.startswith("data:"):
        return src
    base = str(getattr(page, "url", "") or "")
    if base:
        return urljoin(base, src)
    return src


def persist_candidate(
    data_root: Path,
    candidate: CrestCandidate,
    image_bytes: bytes,
    content_type: str | None,
    *,
    refresh: bool,
    registry: TeamSlugRegistry,
) -> str:
    return persist_crest(
        data_root,
        display_name=candidate.display_name,
        image_bytes=image_bytes,
        content_type=content_type,
        contestant_id=candidate.contestant_id,
        refresh=refresh,
        registry=registry,
        image_url=candidate.image_url,
    )


def run_crests_year_loop(
    data_root: Path,
    options: list[SeasonOption],
    html_for_option: Callable[[SeasonOption], str],
    fetch_bytes: Callable[[str], tuple[bytes, str | None]],
    *,
    refresh: bool = False,
    delay: float = 0.0,
    progress: ProgressFn | None = None,
    page: Any | None = None,
    squads_for_option: SquadsFn | None = None,
) -> CrestsRunResult:
    """Walk Season options, persist one crest per unique club slug."""
    result = CrestsRunResult()
    emit = progress or (lambda _msg: None)
    registry = TeamSlugRegistry()
    handled: set[str] = set()

    for index, option in enumerate(options):
        result.years_visited.append(option.year)
        payload: dict[str, Any] | None = None
        if squads_for_option is not None:
            try:
                payload = squads_for_option(option)
            except Exception:  # noqa: BLE001 — fall back to HTML
                payload = None
        candidates: list[CrestCandidate] = []
        if payload is not None:
            candidates = candidates_from_squads_payload(
                payload, season_year=option.year
            )
            emit(f"crests {option.year}: {len(candidates)} clubs from squads")
        if not candidates:
            html = html_for_option(option)
            candidates = extract_crest_candidates(html, season_year=option.year)
            emit(f"crests {option.year}: {len(candidates)} clubs from HTML")
        for candidate in candidates:
            if page is not None:
                candidate.image_url = _absolute_url(page, candidate.image_url)
            slug = registry.slug_for(candidate.display_name, candidate.contestant_id)
            if slug in handled:
                continue
            existing = existing_crest_path(data_root, slug)
            if existing is not None and not refresh:
                emit(f"SKIP crest {slug}")
                result.skipped += 1
                handled.add(slug)
                continue
            if not candidate.image_url:
                emit(f"FAIL crest {slug}: missing image src")
                result.missing += 1
                handled.add(slug)
                continue
            emit(f"FETCH crest {slug}")
            try:
                image_bytes, content_type = fetch_bytes(candidate.image_url)
            except Exception as exc:  # noqa: BLE001 — club isolation
                emit(f"FAIL crest {slug}: {exc}")
                result.failed += 1
                handled.add(slug)
                continue
            status = persist_candidate(
                data_root,
                candidate,
                image_bytes,
                content_type,
                refresh=refresh,
                registry=registry,
            )
            handled.add(slug)
            if status == "written":
                result.written += 1
                path = existing_crest_path(data_root, slug)
                if path is not None:
                    result.files.append(str(path))
                result.slugs_written.append(slug)
                emit(f"OK crest {slug}")
            elif status == "skipped":
                result.skipped += 1
                emit(f"SKIP crest {slug}")
            else:
                result.failed += 1
                emit(f"FAIL crest {slug}: empty image")
        if delay > 0 and index < len(options) - 1:
            time.sleep(delay)
    return result


def capture_crests_from_page(
    page: Any,
    data_root: Path,
    *,
    year_filter: int | None = None,
    delay: float = 0.0,
    refresh: bool = False,
    progress: ProgressFn | None = None,
) -> CrestsRunResult:
    options = filter_season_options(read_season_options(page), year_filter)

    def html_for_option(option: SeasonOption) -> str:
        """Fallback when no squads roster is available."""
        href = season_page_url(option)
        if href and callable(getattr(page, "goto", None)):
            chunks: list[str] = []
            goto_and_wait(page, teams_url_from_player_stats_url(href), settle_ms=2_500)
            _wait_for_crest_dom(page)
            chunks.append(_page_html(page))
            goto_and_wait(page, href, settle_ms=1_500)
            _wait_for_crest_dom(page)
            chunks.append(_page_html(page))
            return "\n".join(chunks)
        _select_season(page, option)
        _wait_for_crest_dom(page)
        return _page_html(page)

    def squads_for_option(option: SeasonOption) -> dict[str, Any] | None:
        local = load_local_squads(data_root, option.year)
        if local is not None:
            return local
        return fetch_squads_for_option(page, option)

    def fetch_bytes(url: str) -> tuple[bytes, str | None]:
        return fetch_crest_bytes(page, url)

    return run_crests_year_loop(
        data_root,
        options,
        html_for_option,
        fetch_bytes,
        refresh=refresh,
        delay=delay,
        progress=progress,
        page=page,
        squads_for_option=squads_for_option,
    )


def run_crests_ingest(
    data_root: Path,
    rules: CompetitionRules,
    *,
    torneo: str | None = None,
    delay: float = 2.0,
    refresh: bool = False,
    headless: bool = True,
    progress: ProgressFn | None = None,
    page: Any | None = None,
) -> CrestsRunResult:
    """Discover Player Stats, walk Season options, persist unique crests."""
    year_filter = parse_torneo_year(torneo)
    if page is not None:
        return capture_crests_from_page(
            page,
            data_root,
            year_filter=year_filter,
            delay=delay,
            refresh=refresh,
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
                raise CrestsCaptureError(
                    "No se encontró una página Player Stats allowlisted de Liga Profesional"
                )
            goto_and_wait(live_page, stats_url)
            return capture_crests_from_page(
                live_page,
                data_root,
                year_filter=year_filter,
                delay=delay,
                refresh=refresh,
                progress=progress,
            )
    except DiscoveryBrowserError:
        raise
    except CrestsCaptureError:
        raise
    except Exception as exc:
        raise CrestsCaptureError(f"No se pudo capturar escudos: {exc}") from exc
