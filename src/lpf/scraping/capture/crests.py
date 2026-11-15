"""Capture club crest images for every squad contestant.

The squads feed has the full Liga Profesional roster (~30). Crest bytes come
from Opta OMO (the same ``image.php`` URLs the Scoresway Teams tab uses).
The public ``optasports.com`` CDN is a placeholder for almost every LPF club
and MUST NOT be persisted.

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
from urllib.parse import parse_qsl, parse_qs, urlencode, urljoin, urlparse, urlunparse

from lpf.core.media import (
    is_low_res_crest,
    is_low_res_crest_file,
    is_placeholder_crest,
    is_placeholder_crest_file,
    png_dimensions,
)
from lpf.core.paths import resolve_players_file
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
    promote_prefixed_crest,
)
from lpf.scraping.store.players_layout import parse_squads_payload

ProgressFn = Callable[[str], None]
SquadsFn = Callable[[SeasonOption], dict[str, Any] | None]

# Scoresway Teams tab serves licensed badges through Opta OMO, not the
# public ``secure.cache.images.core.optasports.com`` CDN (that one is
# almost always the ``OFFICIAL LOGO SOON`` placeholder for LPF clubs).
OPTA_TEAM_CREST_URL = (
    "https://omo.akamai.opta.net/image.php"
    "?h=www.scoresway.com&sport=football&entity=team"
    "&description=badges&dimensions=300&id={contestant_id}"
)

_IMAGE_ACCEPT = (
    "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
)
_OMO_DIMENSION_TRIES = (300, 150, 500)
CrestImageCache = dict[str, tuple[bytes, str | None]]
_TEAM_IMG_SELECTOR = (
    "img.Opta-Image-Team, img.Opta-Image-Team-Medium, "
    "img[class*='Opta-Image-Team'], img[src*='omo.akamai.opta.net']"
)
_CLUBS_PATH_ID = re.compile(r"/clubs/([^/]+)/", re.I)
_OPTA_TEAM_FILE_ID = re.compile(r"/soccer/teams/\d+x\d+/([^/.]+)", re.I)

_LIVE_CREST_JS = """() => {
  const isOmoTeamBadge = (src) => {
    const url = (src || '').toLowerCase();
    return url.includes('omo.akamai.opta.net')
      && url.includes('entity=team')
      && url.includes('badges');
  };
  const isTeamImg = (cls, src) => {
    if (isOmoTeamBadge(src)) return true;
    const tokens = new Set((cls || '').split(/\\s+/).filter(Boolean));
    if (tokens.has('Opta-Image-Player') && !tokens.has('Opta-Image-Team')
        && !tokens.has('Opta-Image-Team-Medium')) {
      return false;
    }
    if (tokens.has('Opta-Image-Team-Medium')) return true;
    return tokens.has('Opta-Image-Team');
  };
  const teamNameNear = (img) => {
    let el = img.nextElementSibling;
    for (let i = 0; i < 8 && el; i += 1) {
      if (el.matches && el.matches('span.Opta-Team')) {
        return (el.textContent || '').trim();
      }
      const inner = el.querySelector && el.querySelector('span.Opta-Team');
      if (inner) return (inner.textContent || '').trim();
      el = el.nextElementSibling;
    }
    const row = img.closest('tr, li, div');
    const nested = row && row.querySelector('span.Opta-Team');
    return nested ? (nested.textContent || '').trim() : '';
  };
  const rows = [];
  for (const img of document.querySelectorAll('img')) {
    const src = img.currentSrc || img.getAttribute('src')
      || img.getAttribute('data-src') || '';
    if (!isTeamImg(img.getAttribute('class') || '', src)) continue;
    if (!src) continue;
    const name = (img.alt || '').trim() || teamNameNear(img);
    rows.push({
      display_name: name,
      image_url: src,
      contestant_id: img.getAttribute('data-contestant-id')
        || img.getAttribute('data-contestantid') || '',
    });
  }
  return rows;
}"""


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


def is_scoresway_team_badge_url(url: str) -> bool:
    """True for Opta OMO team badge URLs used on the Scoresway Teams tab."""
    lowered = url.lower()
    return (
        "omo.akamai.opta.net" in lowered
        and "entity=team" in lowered
        and "badges" in lowered
    )


def is_team_crest_img(class_attr: str, src: str = "") -> bool:
    if is_scoresway_team_badge_url(src):
        return True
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
    """Scoresway / Opta OMO badge URL for a contestant id."""
    return OPTA_TEAM_CREST_URL.format(contestant_id=contestant_id.strip())


def with_omo_dimensions(url: str, dimensions: int) -> str:
    """Set ``dimensions=`` on an Opta OMO badge URL."""
    parsed = urlparse(url)
    if "omo.akamai.opta.net" not in parsed.netloc.lower():
        return url
    pairs = [
        (key, str(dimensions) if key.lower() == "dimensions" else value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
    ]
    if not any(key.lower() == "dimensions" for key, _ in pairs):
        pairs.append(("dimensions", str(dimensions)))
    return urlunparse(parsed._replace(query=urlencode(pairs)))


def _png_side(data: bytes) -> int:
    size = png_dimensions(data)
    return max(size) if size else 0


def remember_omo_image(
    cache: CrestImageCache,
    url: str,
    payload: bytes,
    content_type: str | None,
) -> None:
    """Keep the largest intercepted badge per URL and contestant id."""
    if not payload:
        return
    previous = cache.get(url)
    if previous is None or _png_side(payload) >= _png_side(previous[0]):
        cache[url] = (payload, content_type)
    contestant_id = contestant_id_from_attrs({}, url)
    if not contestant_id:
        return
    key = f"id:{contestant_id}"
    previous = cache.get(key)
    if previous is None or _png_side(payload) >= _png_side(previous[0]):
        cache[key] = (payload, content_type)


def attach_omo_response_cache(page: Any, cache: CrestImageCache) -> None:
    """Record team-badge bodies as the Teams tab ``<img>`` tags load them."""
    on = getattr(page, "on", None)
    if not callable(on):
        return

    def _on_response(response: Any) -> None:
        url = str(getattr(response, "url", "") or "")
        if not is_scoresway_team_badge_url(url):
            return
        status = getattr(response, "status", 200)
        if status not in (200, None):
            return
        getter = getattr(response, "body", None)
        try:
            payload = getter() if callable(getter) else None
        except Exception:  # noqa: BLE001 — body may already be released
            return
        if not isinstance(payload, bytes) or not payload:
            return
        remember_omo_image(cache, url, payload, _response_content_type(response))

    on("response", _on_response)


def _squad_slug_name(squad: dict[str, Any]) -> str:
    """Name used for ``crests/{slug}`` — same family as event folder slugs.

    Fixtures slugify matchInfo contestant ``name`` (``Rosario Central``), not
    the official ``contestantName`` (``CA Rosario Central``).
    """
    for key in (
        "contestantClubName",
        "contestantShortName",
        "contestantOptaShortName",
        "contestantName",
        "contestantOptaOfficialName",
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
        name = _squad_slug_name(row)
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
    path = resolve_players_file(data_root, year)
    if not path.is_file():
        return None
    try:
        return parse_squads_payload(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def contestant_id_from_attrs(attrs: dict[str, str], src: str) -> str | None:
    for key, value in attrs.items():
        if key.lower() in {"data-contestant-id", "data-contestantid"} and value.strip():
            return value.strip()
    parsed = urlparse(src)
    if "omo.akamai.opta.net" in parsed.netloc.lower():
        values = parse_qs(parsed.query).get("id") or []
        if values and values[0].strip():
            return values[0].strip()
    match = _CLUBS_PATH_ID.search(src)
    if match:
        return match.group(1)
    match = _OPTA_TEAM_FILE_ID.search(src)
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
            src = mapping.get("src", "").strip() or mapping.get("data-src", "").strip()
            if not is_team_crest_img(mapping.get("class", ""), src):
                return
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


def fetch_crest_bytes(
    page: Any,
    url: str,
    cache: CrestImageCache | None = None,
) -> tuple[bytes, str | None]:
    """Prefer intercepted ``<img>`` bytes; fall back to an image-like request.

    ``page.request.get`` without image ``Accept`` headers often returns a
    20×20 thumbnail from OMO. The Teams tab load is the high-quality source.
    """
    best: tuple[bytes, str | None] = (b"", None)
    for candidate_url in _fetch_url_candidates(url):
        cached = _cache_lookup(cache, candidate_url)
        if cached is not None and _is_usable_crest(cached[0]):
            return cached
        fetched = _fetch_via_request(page, candidate_url)
        if _is_usable_crest(fetched[0]) and _png_side(fetched[0]) >= _png_side(best[0]):
            best = fetched
        elif fetched[0] and _png_side(fetched[0]) > _png_side(best[0]):
            best = fetched
        if _is_usable_crest(best[0]):
            return best
    if cache:
        cached = _cache_lookup(cache, url)
        if cached is not None and _png_side(cached[0]) > _png_side(best[0]):
            best = cached
    return best


def _fetch_url_candidates(url: str) -> list[str]:
    urls = [url]
    for dimension in _OMO_DIMENSION_TRIES:
        variant = with_omo_dimensions(url, dimension)
        if variant not in urls:
            urls.append(variant)
    return urls


def _cache_lookup(
    cache: CrestImageCache | None,
    url: str,
) -> tuple[bytes, str | None] | None:
    if not cache:
        return None
    if url in cache:
        return cache[url]
    contestant_id = contestant_id_from_attrs({}, url)
    if contestant_id:
        return cache.get(f"id:{contestant_id}")
    return None


def _is_usable_crest(data: bytes) -> bool:
    return bool(data) and not is_placeholder_crest(data) and not is_low_res_crest(data)


def _fetch_via_request(page: Any, url: str) -> tuple[bytes, str | None]:
    request = getattr(page, "request", None)
    if request is None:
        return b"", None
    getter = getattr(request, "get", None)
    if not callable(getter):
        return b"", None
    headers = {
        "Referer": "https://www.scoresway.com/",
        "Accept": _IMAGE_ACCEPT,
    }
    try:
        response = getter(url, headers=headers)
    except TypeError:
        try:
            response = getter(url)
        except Exception:  # noqa: BLE001
            return b"", None
    except Exception:  # noqa: BLE001
        return b"", None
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


def _is_opta_team_cdn(url: str) -> bool:
    lowered = url.lower()
    return "optasports.com" in lowered and "/soccer/teams/" in lowered


def _overlay_html_image_urls(
    candidates: list[CrestCandidate],
    html_rows: list[CrestCandidate],
) -> None:
    """Prefer widget ``img`` src over the public Opta CDN placeholder URL."""
    by_id: dict[str, str] = {}
    by_name: dict[str, str] = {}
    for row in html_rows:
        if not row.image_url:
            continue
        if row.contestant_id:
            by_id[row.contestant_id] = row.image_url
        key = row.display_name.strip().casefold()
        if key:
            by_name[key] = row.image_url
    for candidate in candidates:
        incoming = None
        if candidate.contestant_id and candidate.contestant_id in by_id:
            incoming = by_id[candidate.contestant_id]
        if incoming is None:
            incoming = by_name.get(candidate.display_name.strip().casefold())
        if not incoming:
            continue
        if (
            not candidate.image_url
            or _is_opta_team_cdn(candidate.image_url)
            or not _is_opta_team_cdn(incoming)
        ):
            candidate.image_url = incoming


def extract_live_crest_candidates(
    page: Any,
    *,
    season_year: int | None = None,
) -> list[CrestCandidate]:
    """Read rendered team ``img.currentSrc`` from the live widget DOM."""
    evaluate = getattr(page, "evaluate", None)
    if not callable(evaluate):
        return []
    try:
        raw = evaluate(_LIVE_CREST_JS)
    except Exception:  # noqa: BLE001 — duck-typed pages / widget timing
        return []
    if not isinstance(raw, list):
        return []
    unique: list[CrestCandidate] = []
    seen: set[tuple[str, str]] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("display_name") or "").strip()
        url = str(item.get("image_url") or "").strip()
        if not name or not url or url.startswith("blob:"):
            continue
        cid = str(item.get("contestant_id") or "").strip() or None
        if cid is None:
            cid = contestant_id_from_attrs({}, url)
        key = (url, name)
        if key in seen:
            continue
        seen.add(key)
        unique.append(
            CrestCandidate(
                display_name=name,
                image_url=url,
                contestant_id=cid,
                season_year=season_year,
            )
        )
    return unique


def persist_candidate(
    data_root: Path,
    candidate: CrestCandidate,
    image_bytes: bytes,
    content_type: str | None,
    *,
    refresh: bool,
    registry: TeamSlugRegistry,
) -> str:
    if candidate.season_year is None:
        return "failed"
    return persist_crest(
        data_root,
        year=candidate.season_year,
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
    handled: set[tuple[int, str]] = set()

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
        html = html_for_option(option)
        html_rows = extract_crest_candidates(html, season_year=option.year)
        live_rows = (
            extract_live_crest_candidates(page, season_year=option.year)
            if page is not None
            else []
        )
        if candidates:
            _overlay_html_image_urls(candidates, html_rows)
            _overlay_html_image_urls(candidates, live_rows)
        else:
            candidates = live_rows or html_rows
            emit(f"crests {option.year}: {len(candidates)} clubs from HTML")
        for candidate in candidates:
            if page is not None:
                candidate.image_url = _absolute_url(page, candidate.image_url)
            slug = registry.slug_for(candidate.display_name, candidate.contestant_id)
            key = (option.year, slug)
            if key in handled:
                continue
            promote_prefixed_crest(data_root, slug, year=option.year)
            existing = existing_crest_path(data_root, slug, year=option.year)
            if (
                existing is not None
                and not refresh
                and not is_placeholder_crest_file(existing)
                and not is_low_res_crest_file(existing)
            ):
                emit(f"SKIP crest {slug}")
                result.skipped += 1
                handled.add(key)
                continue
            if not candidate.image_url:
                emit(f"FAIL crest {slug}: missing image src")
                result.missing += 1
                handled.add(key)
                continue
            emit(f"FETCH crest {slug}")
            try:
                image_bytes, content_type = fetch_bytes(candidate.image_url)
            except Exception as exc:  # noqa: BLE001 — club isolation
                emit(f"FAIL crest {slug}: {exc}")
                result.failed += 1
                handled.add(key)
                continue
            status = persist_candidate(
                data_root,
                candidate,
                image_bytes,
                content_type,
                refresh=refresh,
                registry=registry,
            )
            handled.add(key)
            if status == "written":
                result.written += 1
                path = existing_crest_path(data_root, slug, year=option.year)
                if path is not None:
                    result.files.append(str(path))
                result.slugs_written.append(slug)
                emit(f"OK crest {slug}")
            elif status == "skipped":
                result.skipped += 1
                emit(f"SKIP crest {slug}")
            else:
                result.failed += 1
                reason = "empty image"
                if not image_bytes or is_placeholder_crest(image_bytes):
                    reason = "placeholder or empty image"
                elif is_low_res_crest(image_bytes):
                    reason = "low-resolution thumbnail"
                emit(f"FAIL crest {slug}: {reason}")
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
    image_cache: CrestImageCache = {}
    attach_omo_response_cache(page, image_cache)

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
        return fetch_crest_bytes(page, url, image_cache)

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
