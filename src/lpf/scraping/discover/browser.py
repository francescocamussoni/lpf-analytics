"""Shared Playwright helpers for Scoresway discovery."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

SCORESWAY_BASE = "https://www.scoresway.com/en_GB"
COMPETITIONS_URL = f"{SCORESWAY_BASE}/soccer/competitions"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

JSONP_RE = re.compile(r"^[^(]+\((.*)\)\s*;?\s*$", re.DOTALL)


class DiscoveryBrowserError(Exception):
    """Could not launch or use the browser for discovery."""


def parse_jsonp(text: str) -> dict[str, Any]:
    """Parse Perform/Opta JSONP callback payloads."""
    match = JSONP_RE.match(text.strip())
    if not match:
        raise ValueError("Respuesta no es JSONP válido")
    return json.loads(match.group(1))


@contextmanager
def discovery_session(
    *,
    headless: bool = True,
    locale: str = "en-GB",
) -> Iterator[tuple[Browser, BrowserContext, Page]]:
    """Open a browser session tuned for Scoresway (Chrome channel when available)."""
    try:
        with sync_playwright() as playwright:
            launch_kwargs: dict[str, Any] = {"headless": headless}
            try:
                browser = playwright.chromium.launch(channel="chrome", **launch_kwargs)
            except Exception:  # noqa: BLE001 — Chrome channel may be missing
                browser = playwright.chromium.launch(**launch_kwargs)
            context = browser.new_context(
                locale=locale,
                user_agent=DEFAULT_USER_AGENT,
                viewport={"width": 1366, "height": 768},
            )
            page = context.new_page()
            try:
                yield browser, context, page
            finally:
                browser.close()
    except Exception as exc:
        raise DiscoveryBrowserError(f"No se pudo abrir el navegador: {exc}") from exc


def goto_and_wait(page: Page, url: str, *, timeout_ms: int = 60_000, settle_ms: int = 5_000) -> None:
    page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    page.wait_for_timeout(settle_ms)


def collect_soccer_links(page: Page) -> list[str]:
    hrefs = page.eval_on_selector_all(
        'a[href*="/soccer/"]',
        "els => [...new Set(els.map(e => e.href))]",
    )
    normalized: list[str] = []
    for href in hrefs:
        if "/en_GB/" not in href:
            continue
        normalized.append(href.split("?")[0].rstrip("/"))
    return normalized
