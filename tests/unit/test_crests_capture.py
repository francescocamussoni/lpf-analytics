"""T021 — crests capture with a duck-typed page mock."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lpf.core.paths import crest_file, players_file
from lpf.scraping.capture.crests import capture_crests_from_page
from lpf.scraping.store.crests_layout import persist_crest

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8

_HTML_2026 = """
<html><body>
  <img class="Opta-Image-Team Opta-Image-Medium"
       src="https://example.test/crests/alpha.png" alt="Alpha FC" />
  <span class="Opta-Team">Alpha FC</span>
</body></html>
"""

_HTML_2025 = """
<html><body>
  <img class="Opta-Image-Team Opta-Image-Medium"
       src="https://example.test/crests/alpha.png" alt="Alpha FC" />
  <span class="Opta-Team">Alpha FC</span>
  <img class="Opta-Image-Team Opta-Image-Medium"
       src="https://example.test/crests/beta.png" alt="Beta FC" />
  <span class="Opta-Team">Beta FC</span>
</body></html>
"""

_DROPDOWN = [
    {"text": "2026", "value": "/en_GB/soccer/liga-profesional-argentina-2026/aaa/player-stats"},
    {"text": "2025", "value": "/en_GB/soccer/liga-profesional-argentina-2025/bbb/player-stats"},
]


class FakeAPIResponse:
    def __init__(self, payload: bytes, content_type: str = "image/png") -> None:
        self._payload = payload
        self.headers = {"content-type": content_type}

    def body(self) -> bytes:
        return self._payload


class FakeRequest:
    def __init__(self, images: dict[str, bytes]) -> None:
        self._images = images

    def get(self, url: str) -> FakeAPIResponse:
        if url in self._images:
            return FakeAPIResponse(self._images[url])
        if "optasports.com" in url and "/soccer/teams/" in url:
            return FakeAPIResponse(_PNG)
        if "omo.akamai.opta.net" in url and "entity=team" in url:
            return FakeAPIResponse(_PNG)
        raise KeyError(url)


class FakePage:
    def __init__(
        self,
        raw_options: list[dict[str, str]],
        html_by_year: dict[int, str],
        images: dict[str, bytes],
    ) -> None:
        self._raw_options = raw_options
        self._html_by_year = html_by_year
        self._year = int(raw_options[0]["text"])
        self.request = FakeRequest(images)

    def eval_on_selector_all(self, selector: str, script: str) -> list[dict[str, str]]:
        return self._raw_options

    def wait_for_timeout(self, ms: int) -> None:
        return None

    def goto(self, url: str, **kwargs: Any) -> None:
        years = [int(token) for token in url.replace("/", "-").split("-") if token.isdigit() and len(token) == 4]
        if years:
            self._year = years[-1]

    def select_option(self, selector: str, label: str | None = None, **kwargs: Any) -> None:
        if selector == "select" or "compselect" in selector:
            raise AssertionError(f"must not target competition select: {selector}")
        raw = str(label or kwargs.get("value") or "0")
        self._year = int(raw) if raw.isdigit() else self._year

    def content(self) -> str:
        return self._html_by_year[self._year]


def _page() -> FakePage:
    return FakePage(
        _DROPDOWN,
        {2026: _HTML_2026, 2025: _HTML_2025},
        {
            "https://example.test/crests/alpha.png": _PNG,
            "https://example.test/crests/beta.png": _PNG + b"B",
        },
    )


def test_capture_two_seasons_club_only_in_2025(tmp_path: Path) -> None:
    result = capture_crests_from_page(_page(), tmp_path)
    assert result.years_visited == [2026, 2025]
    assert result.written == 3
    assert crest_file(tmp_path, "alpha-fc", ext="png", year=2026).is_file()
    assert crest_file(tmp_path, "alpha-fc", ext="png", year=2025).is_file()
    assert crest_file(tmp_path, "beta-fc", ext="png", year=2025).is_file()
    assert not players_file(tmp_path, 2026).exists()
    assert not players_file(tmp_path, 2025).exists()
    events = tmp_path / "events"
    if events.exists():
        assert list(events.rglob("*.events.json")) == []


def test_second_run_skips_existing_crest(tmp_path: Path) -> None:
    persist_crest(
        tmp_path,
        year=2026,
        display_name="Alpha FC",
        image_bytes=_PNG,
        content_type="image/png",
    )
    before = crest_file(tmp_path, "alpha-fc", ext="png", year=2026).read_bytes()
    result = capture_crests_from_page(_page(), tmp_path)
    assert result.skipped >= 1
    assert crest_file(tmp_path, "alpha-fc", ext="png", year=2026).read_bytes() == before
    assert crest_file(tmp_path, "beta-fc", ext="png", year=2025).is_file()


def test_year_filter_does_not_see_2025_only_club(tmp_path: Path) -> None:
    result = capture_crests_from_page(_page(), tmp_path, year_filter=2026)
    assert result.years_visited == [2026]
    assert crest_file(tmp_path, "alpha-fc", ext="png", year=2026).is_file()
    assert not crest_file(tmp_path, "beta-fc", ext="png", year=2026).exists()


def test_local_squads_roster_covers_clubs_missing_from_html(tmp_path: Path) -> None:
    from lpf.scraping.store.players_layout import persist_squads_year

    persist_squads_year(
        tmp_path,
        2026,
        {
            "squad": [
                {
                    "contestantId": "id-alpha",
                    "contestantName": "Alpha FC",
                    "person": [{"id": "p1", "matchName": "A. One"}],
                },
                {
                    "contestantId": "id-gamma",
                    "contestantName": "Gamma FC",
                    "person": [{"id": "p2", "matchName": "G. Two"}],
                },
            ]
        },
    )
    result = capture_crests_from_page(_page(), tmp_path, year_filter=2026)
    assert result.written == 2
    assert crest_file(tmp_path, "alpha-fc", ext="png", year=2026).is_file()
    assert crest_file(tmp_path, "gamma-fc", ext="png", year=2026).is_file()


def test_squads_fetch_uses_html_widget_url(tmp_path: Path) -> None:
    from lpf.scraping.store.players_layout import persist_squads_year

    persist_squads_year(
        tmp_path,
        2026,
        {
            "squad": [
                {
                    "contestantId": "id-alpha",
                    "contestantName": "Alpha FC",
                    "person": [{"id": "p1", "matchName": "A. One"}],
                }
            ]
        },
    )

    class StrictRequest(FakeRequest):
        def get(self, url: str) -> FakeAPIResponse:
            if "optasports.com" in url:
                raise AssertionError(f"must not fetch Opta CDN: {url}")
            return super().get(url)

    page = _page()
    page.request = StrictRequest(
        {"https://example.test/crests/alpha.png": _PNG}
    )
    result = capture_crests_from_page(page, tmp_path, year_filter=2026)
    assert result.written == 1
    assert crest_file(tmp_path, "alpha-fc", ext="png", year=2026).read_bytes() == _PNG


def test_existing_placeholder_is_refetched(tmp_path: Path, monkeypatch) -> None:
    persist_crest(
        tmp_path,
        year=2026,
        display_name="Alpha FC",
        image_bytes=_PNG,
        content_type="image/png",
    )
    path = crest_file(tmp_path, "alpha-fc", ext="png", year=2026)

    def _is_placeholder(existing: Path) -> bool:
        return existing == path

    monkeypatch.setattr(
        "lpf.scraping.capture.crests.is_placeholder_crest_file",
        _is_placeholder,
    )
    monkeypatch.setattr(
        "lpf.scraping.store.crests_layout.is_placeholder_crest_file",
        _is_placeholder,
    )
    result = capture_crests_from_page(_page(), tmp_path, year_filter=2026)
    assert result.skipped == 0
    assert result.written == 1
    assert path.read_bytes() == _PNG
