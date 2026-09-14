"""T014 — squads capture with a duck-typed page mock."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lpf.core.paths import players_file
from lpf.scraping.capture.player_stats import SeasonOption
from lpf.scraping.capture.squads import capture_squads_from_page, run_squads_year_loop
from lpf.scraping.store.players_layout import persist_squads_year

_VALID = {
    "squad": [
        {
            "contestantId": "team-a",
            "contestantName": "Alpha",
            "person": [{"id": "p1", "matchName": "A. One", "lastName": "One"}],
        }
    ]
}
_VALID_2025 = {
    "squad": [
        {
            "contestantId": "team-b",
            "contestantName": "Beta",
            "person": [{"id": "p2", "matchName": "B. Two", "lastName": "Two"}],
        }
    ]
}


class FakeResponse:
    def __init__(self, payload: dict[str, Any] | None) -> None:
        self.url = "https://api.performfeeds.com/soccerdata/squads/token/feed"
        self.status = 200
        self._payload = payload

    def json(self) -> dict[str, Any] | None:
        return self._payload

    def text(self) -> str:
        if self._payload is None:
            return ""
        return json.dumps(self._payload)


class FakePage:
    def __init__(
        self,
        raw_options: list[dict[str, str]],
        payloads: dict[int, dict[str, Any] | None],
    ) -> None:
        self._raw_options = raw_options
        self._payloads = payloads
        self._handlers: list[Any] = []

    def eval_on_selector_all(self, selector: str, script: str) -> list[dict[str, str]]:
        return self._raw_options

    def on(self, event: str, handler: Any) -> None:
        if event == "response":
            self._handlers.append(handler)

    def wait_for_timeout(self, ms: int) -> None:
        return None

    def goto(self, url: str, **kwargs: Any) -> None:
        years = [int(token) for token in url.replace("/", "-").split("-") if token.isdigit() and len(token) == 4]
        if not years:
            return
        year = years[-1]
        response = FakeResponse(self._payloads.get(year))
        for handler in self._handlers:
            handler(response)

    def select_option(self, selector: str, label: str | None = None, **kwargs: Any) -> None:
        if selector == "select" or "compselect" in selector:
            raise AssertionError(f"must not target competition select: {selector}")
        raw = str(label or kwargs.get("value") or "0")
        year = int(raw) if raw.isdigit() else 0
        response = FakeResponse(self._payloads.get(year))
        for handler in self._handlers:
            handler(response)


_DROPDOWN = [
    {"text": "2026", "value": "/en_GB/soccer/liga-profesional-argentina-2026/aaa/player-stats"},
    {"text": "2025", "value": "/en_GB/soccer/liga-profesional-argentina-2025/bbb/player-stats"},
]


def test_capture_both_dropdown_years(tmp_path: Path) -> None:
    page = FakePage(_DROPDOWN, {2026: _VALID, 2025: _VALID_2025})
    result = capture_squads_from_page(page, tmp_path)
    assert result.years_written == [2026, 2025]
    assert players_file(tmp_path, 2026).is_file()
    assert players_file(tmp_path, 2025).is_file()
    assert not (tmp_path / "crests").exists() or not any((tmp_path / "crests").iterdir())
    events = tmp_path / "events"
    if events.exists():
        assert list(events.rglob("*.events.json")) == []


def test_capture_filters_single_year(tmp_path: Path) -> None:
    page = FakePage(_DROPDOWN, {2026: _VALID, 2025: _VALID_2025})
    result = capture_squads_from_page(page, tmp_path, year_filter=2026)
    assert result.years_written == [2026]
    assert players_file(tmp_path, 2026).is_file()
    assert not players_file(tmp_path, 2025).exists()


def test_failed_year_preserves_previous_bytes(tmp_path: Path) -> None:
    persist_squads_year(tmp_path, 2026, _VALID)
    before = players_file(tmp_path, 2026).read_bytes()
    options = [SeasonOption(year=2026, label="2026", value="x")]
    result = run_squads_year_loop(tmp_path, options, lambda _opt: None)
    assert result.years_failed == [2026]
    assert players_file(tmp_path, 2026).read_bytes() == before
