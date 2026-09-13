"""Capture matchevent JSON by opening the public Scoresway match page."""

from __future__ import annotations

from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Response, sync_playwright

from lpf.scraping.discover.browser import DEFAULT_USER_AGENT, parse_jsonp
from lpf.scraping.normalize.events import extract_raw_events

MATCH_EVENT_PATH_FRAGMENT = "soccerdata/matchevent"

_MOBILE_VIEWPORT = {"width": 390, "height": 844}
_DESKTOP_VIEWPORT = {"width": 1366, "height": 768}

_COOKIE_SELECTORS = (
    "button:has-text('Accept All')",
    "button:has-text('Accept')",
    "button:has-text('I Accept')",
    "#accept-btn",
)

_PLAYER_STATS_SELECTORS = (
    "text=Player Stats",
    'a[href*="player-stats"]',
    'a:has-text("PLAYER STATS")',
)


class MatcheventCaptureError(Exception):
    """Base error for matchevent capture failures."""


class MatcheventNotFoundError(MatcheventCaptureError):
    """The match page loaded but no matchevent response was observed."""


def matchevent_page_url(match_url: str) -> str:
    """
    Scoresway loads soccerdata/matchevent when the match Player Stats tab opens.
    Convert any match ficha URL to that tab.
    """
    url = match_url.rstrip("/")
    if url.endswith("/player-stats"):
        return url
    if "/match/view/" in url:
        prefix, rest = url.split("/match/view/", 1)
        match_id = rest.split("/", 1)[0]
        return f"{prefix}/match/view/{match_id}/player-stats"
    return f"{url}/player-stats"


def _is_matchevent_response(response: Response) -> bool:
    return MATCH_EVENT_PATH_FRAGMENT in response.url and response.status == 200


def _parse_feed_body(response: Response) -> dict[str, Any] | None:
    try:
        body = response.json()
        if isinstance(body, dict):
            return body
    except (PlaywrightError, ValueError, TypeError):
        pass
    try:
        return parse_jsonp(response.text())
    except (ValueError, TypeError, PlaywrightError):
        return None
    return None


def _is_error_payload(payload: dict[str, Any]) -> bool:
    if payload.get("errorCode"):
        return True
    status = payload.get("httpStatus")
    if status is None:
        return False
    return str(status) not in {"200", "OK"}


def _is_valid_matchevent_payload(payload: dict[str, Any]) -> bool:
    if _is_error_payload(payload):
        return False
    return bool(payload.get("matchInfo") or extract_raw_events(payload))


def _dismiss_cookie_banner(page: Page) -> None:
    for selector in _COOKIE_SELECTORS:
        try:
            button = page.locator(selector).first
            if button.count() and button.is_visible():
                button.click(timeout=2_000)
                page.wait_for_timeout(1_000)
                return
        except PlaywrightError:
            continue


def _try_click_player_stats(page: Page) -> None:
    for selector in _PLAYER_STATS_SELECTORS:
        try:
            link = page.locator(selector).first
            if link.count() and link.is_visible():
                link.click(timeout=5_000)
                page.wait_for_timeout(2_000)
                return
        except PlaywrightError:
            continue


def _scroll_player_stats(page: Page) -> None:
    try:
        page.evaluate(
            """() => {
                window.scrollTo(0, document.body.scrollHeight);
                const table = document.querySelector('table');
                if (table) table.scrollIntoView({ block: 'center' });
            }"""
        )
        page.wait_for_timeout(1_500)
    except PlaywrightError:
        pass


def _poll_captured_state(
    page: Page,
    timeout_ms: int,
    state: list[Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Wait until the response handler fills ``state`` as [payload, url]."""
    elapsed = 0
    step = 500
    while elapsed < timeout_ms:
        if state[0] is not None:
            return state[0], state[1]
        page.wait_for_timeout(step)
        elapsed += step
    return state[0], state[1]


def _reload_for_matchevent(
    page: Page,
    url: str,
    *,
    timeout_ms: int,
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        with page.expect_response(
            lambda response: _is_matchevent_response(response),
            timeout=timeout_ms,
        ) as response_info:
            page.goto(url, wait_until="load", timeout=timeout_ms)
        response = response_info.value
        payload = _parse_feed_body(response)
        if payload and _is_valid_matchevent_payload(payload):
            return payload, response.url
    except PlaywrightError:
        pass
    return None, None


def _goto_player_stats(
    page: Page,
    player_stats_url: str,
    *,
    timeout_ms: int,
    wait_for_feed_ms: int,
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        with page.expect_response(
            lambda response: _is_matchevent_response(response),
            timeout=wait_for_feed_ms,
        ) as response_info:
            page.goto(
                player_stats_url,
                wait_until="domcontentloaded",
                timeout=timeout_ms,
            )
        response = response_info.value
        payload = _parse_feed_body(response)
        if payload and _is_valid_matchevent_payload(payload):
            return payload, response.url
    except PlaywrightError:
        try:
            page.goto(
                player_stats_url,
                wait_until="domcontentloaded",
                timeout=timeout_ms,
            )
        except PlaywrightError:
            return None, None

    _dismiss_cookie_banner(page)
    return None, None


def _capture_from_page(
    page: Page,
    *,
    match_url: str,
    player_stats_url: str,
    timeout_ms: int,
    observed_feeds: set[str],
) -> tuple[dict[str, Any] | None, str | None]:
    captured: dict[str, Any] | None = None
    capture_url: str | None = None
    wait_for_feed_ms = min(30_000, max(10_000, timeout_ms // 4))
    capture_state: list[Any] = [None, None]

    def on_response(response: Response) -> None:
        nonlocal captured, capture_url
        url = response.url
        if "performfeeds.com/soccerdata/" in url:
            feed_name = url.split("/soccerdata/", 1)[1].split("/", 1)[0]
            observed_feeds.add(feed_name)
        if captured is not None or not _is_matchevent_response(response):
            return
        payload = _parse_feed_body(response)
        if payload and _is_valid_matchevent_payload(payload):
            captured = payload
            capture_url = url
            capture_state[0] = payload
            capture_state[1] = url

    page.on("response", on_response)

    payload, url = _goto_player_stats(
        page,
        player_stats_url,
        timeout_ms=timeout_ms,
        wait_for_feed_ms=wait_for_feed_ms,
    )
    if payload:
        return payload, url

    payload, url = _poll_captured_state(page, 8_000, capture_state)
    if payload:
        return payload, url

    _scroll_player_stats(page)
    payload, url = _poll_captured_state(page, 8_000, capture_state)
    if payload:
        return payload, url

    page.goto(match_url, wait_until="domcontentloaded", timeout=timeout_ms)
    _dismiss_cookie_banner(page)
    _try_click_player_stats(page)
    _scroll_player_stats(page)

    payload, url = _poll_captured_state(page, 12_000, capture_state)
    if payload:
        return payload, url

    payload, url = _reload_for_matchevent(
        page,
        player_stats_url,
        timeout_ms=min(timeout_ms, wait_for_feed_ms),
    )
    if payload:
        return payload, url

    return _poll_captured_state(page, 5_000, capture_state)


def capture_matchevent_payload(
    match_url: str,
    *,
    timeout_ms: int = 90_000,
    headless: bool = True,
) -> dict[str, Any]:
    """
    Open the Player Stats tab of the public match page and return the matchevent
    feed JSON that Scoresway loads (visible in DevTools → Sources/Network).
    """
    player_stats_url = matchevent_page_url(match_url)
    observed_feeds: set[str] = set()
    captured: dict[str, Any] | None = None
    capture_url: str | None = None

    viewports = (_MOBILE_VIEWPORT, _DESKTOP_VIEWPORT)

    try:
        with sync_playwright() as playwright:
            launch_kwargs: dict[str, Any] = {"headless": headless}
            try:
                browser = playwright.chromium.launch(channel="chrome", **launch_kwargs)
            except Exception:  # noqa: BLE001 — Chrome channel may be missing
                browser = playwright.chromium.launch(**launch_kwargs)

            for viewport in viewports:
                observed_feeds.clear()
                context = browser.new_context(
                    locale="en-GB",
                    user_agent=DEFAULT_USER_AGENT,
                    viewport=viewport,  # type: ignore[arg-type]
                    is_mobile=viewport == _MOBILE_VIEWPORT,
                    has_touch=viewport == _MOBILE_VIEWPORT,
                )
                page = context.new_page()
                try:
                    captured, capture_url = _capture_from_page(
                        page,
                        match_url=match_url,
                        player_stats_url=player_stats_url,
                        timeout_ms=timeout_ms,
                        observed_feeds=observed_feeds,
                    )
                finally:
                    context.close()
                if captured is not None:
                    break

            browser.close()
    except PlaywrightError as exc:
        raise MatcheventCaptureError(f"No se pudo abrir la ficha: {exc}") from exc

    if captured is None:
        feeds = ", ".join(sorted(observed_feeds)) or "(ninguno)"
        raise MatcheventNotFoundError(
            "La ficha cargó pero no se interceptó soccerdata/matchevent en Player Stats "
            f"(feeds Perform vistos: {feeds})"
        )

    captured["_capture_meta"] = {
        "matchevent_url": capture_url,
        "match_page_url": match_url,
        "player_stats_url": player_stats_url,
    }
    return captured
