"""T017 — Extract team-image ``src`` and club name from Player Stats HTML.

Imports ``lpf.scraping.capture.crests`` (implemented in T019).
"""

from __future__ import annotations

from pathlib import Path

from lpf.scraping.capture.crests import extract_crest_candidates
from lpf.scraping.domain.names import slugify_team

_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "crests"
    / "player_stats_ranking.html"
)


def test_extract_fixture_src_and_club_names() -> None:
    html = _FIXTURE.read_text(encoding="utf-8")
    rows = extract_crest_candidates(html, season_year=2026)
    by_name = {row.display_name: row for row in rows}
    assert "CA Gimnasia y Esgrima de Mendoza" in by_name
    assert "CS Independiente Rivadavia" in by_name
    gimnasia = by_name["CA Gimnasia y Esgrima de Mendoza"]
    rivadavia = by_name["CS Independiente Rivadavia"]
    assert gimnasia.image_url == "https://example.test/crests/gimnasia-mendoza.png"
    assert rivadavia.image_url == (
        "https://example.test/crests/independiente-rivadavia.png"
    )
    assert gimnasia.season_year == 2026
    assert slugify_team(gimnasia.display_name) == "ca-gimnasia-y-esgrima-de-mendoza"


def test_extract_does_not_use_player_names_as_clubs() -> None:
    html = _FIXTURE.read_text(encoding="utf-8")
    names = {row.display_name for row in extract_crest_candidates(html)}
    assert "A. Módica" not in names
    assert "A. Arce" not in names


def test_extract_dedupes_same_club_on_one_page() -> None:
    html = """
    <html><body>
      <img class="Opta-Image-Team Opta-Image-Medium"
           src="https://example.test/a.png" alt="Banfield" />
      <span class="Opta-Team">Banfield</span>
      <img class="Opta-Image-Team Opta-Image-Medium"
           src="https://example.test/a.png" alt="Banfield" />
      <span class="Opta-Team">Banfield</span>
    </body></html>
    """
    rows = extract_crest_candidates(html)
    assert len(rows) == 1
    assert rows[0].display_name == "Banfield"
    assert rows[0].image_url == "https://example.test/a.png"


def test_extract_ignores_player_photos() -> None:
    html = """
    <html><body>
      <img class="Opta-Image Opta-Image-Player"
           src="https://example.test/players/modica.jpg" alt="A. Módica" />
      <span class="Opta-Player-Name">A. Módica</span>
      <img class="Opta-Image-Team-Medium"
           src="https://example.test/crests/banfield.png" alt="Banfield" />
      <span class="Opta-Team">Banfield</span>
    </body></html>
    """
    rows = extract_crest_candidates(html)
    assert len(rows) == 1
    assert rows[0].display_name == "Banfield"
    assert "players/modica" not in rows[0].image_url


def test_extract_contestant_id_from_data_attr_or_url() -> None:
    html = """
    <html><body>
      <img class="Opta-Image-Team Opta-Image-Medium"
           data-contestant-id="9da8s"
           src="https://example.test/clubs/9da8s/crest.png" alt="Banfield" />
      <span class="Opta-Team">Banfield</span>
    </body></html>
    """
    rows = extract_crest_candidates(html)
    assert len(rows) == 1
    assert rows[0].contestant_id == "9da8s"


def test_candidates_from_squads_payload_uses_omo_badge_url() -> None:
    from lpf.scraping.capture.crests import (
        candidates_from_squads_payload,
        opta_crest_url,
    )

    rows = candidates_from_squads_payload(
        {
            "squad": [
                {
                    "contestantId": "7tev5pifn8hdy4vlts0coha1b",
                    "contestantName": "AA Argentinos Juniors",
                },
                {
                    "contestantId": "40t5qm271m6s8i8r6hdlqdzv5",
                    "contestantName": "AA Estudiantes de Río Cuarto",
                },
            ]
        },
        season_year=2026,
    )
    assert len(rows) == 2
    assert rows[0].display_name == "AA Argentinos Juniors"
    assert rows[0].image_url == opta_crest_url("7tev5pifn8hdy4vlts0coha1b")
    assert "omo.akamai.opta.net" in rows[0].image_url
    assert rows[0].contestant_id == "7tev5pifn8hdy4vlts0coha1b"


def test_candidates_from_squads_prefer_club_name_for_event_slug() -> None:
    from lpf.scraping.capture.crests import candidates_from_squads_payload
    from lpf.scraping.domain.names import slugify_team

    rows = candidates_from_squads_payload(
        {
            "squad": [
                {
                    "contestantId": "id-central",
                    "contestantName": "CA Rosario Central",
                    "contestantClubName": "Rosario Central",
                    "contestantShortName": "Central",
                }
            ]
        }
    )
    assert len(rows) == 1
    assert rows[0].display_name == "Rosario Central"
    assert slugify_team(rows[0].display_name) == "rosario-central"


def test_overlay_prefers_widget_url_over_opta_cdn() -> None:
    from lpf.scraping.capture.crests import (
        CrestCandidate,
        _overlay_html_image_urls,
        opta_crest_url,
    )

    contestant_id = "id-central"
    squads = [
        CrestCandidate(
            display_name="Rosario Central",
            image_url=opta_crest_url(contestant_id),
            contestant_id=contestant_id,
        )
    ]
    widget = [
        CrestCandidate(
            display_name="Rosario Central",
            image_url="https://example.test/widget/central.png",
            contestant_id=contestant_id,
        )
    ]
    _overlay_html_image_urls(squads, widget)
    assert squads[0].image_url == "https://example.test/widget/central.png"


def test_extract_live_crest_candidates_from_evaluate() -> None:
    from lpf.scraping.capture.crests import extract_live_crest_candidates

    class FakeEvalPage:
        def evaluate(self, _script: str) -> list[dict[str, str]]:
            return [
                {
                    "display_name": "Banfield",
                    "image_url": "https://example.test/live/banfield.png",
                    "contestant_id": "id-ban",
                },
                {
                    "display_name": "",
                    "image_url": "https://example.test/skip.png",
                    "contestant_id": "",
                },
            ]

    rows = extract_live_crest_candidates(FakeEvalPage(), season_year=2026)
    assert len(rows) == 1
    assert rows[0].display_name == "Banfield"
    assert rows[0].image_url == "https://example.test/live/banfield.png"
    assert rows[0].contestant_id == "id-ban"
    assert rows[0].season_year == 2026


def test_with_omo_dimensions_replaces_query() -> None:
    from lpf.scraping.capture.crests import opta_crest_url, with_omo_dimensions

    url = opta_crest_url("abc123")
    assert "dimensions=300" in url
    bumped = with_omo_dimensions(url, 150)
    assert "dimensions=150" in bumped
    assert "id=abc123" in bumped


def test_fetch_uses_intercepted_img_bytes_over_tiny_request() -> None:
    import struct
    import zlib

    from lpf.scraping.capture.crests import (
        fetch_crest_bytes,
        remember_omo_image,
    )

    def png(width: int, height: int) -> bytes:
        def chunk(tag: bytes, data: bytes) -> bytes:
            crc = zlib.crc32(tag + data) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

        ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        raw = b"".join(b"\x00" + (b"\xff\x00\x00" * width) for _ in range(height))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    tiny = png(20, 20)
    full = png(150, 150)
    url = (
        "https://omo.akamai.opta.net/image.php"
        "?h=www.scoresway.com&sport=football&entity=team"
        "&description=badges&dimensions=150&id=club-1"
    )

    class TinyResponse:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload
            self.headers = {"content-type": "image/png"}

        def body(self) -> bytes:
            return self._payload

    class TinyRequest:
        def get(self, _url: str, **_kwargs: object) -> TinyResponse:
            return TinyResponse(tiny)

    class Page:
        request = TinyRequest()

    cache: dict[str, tuple[bytes, str | None]] = {}
    remember_omo_image(cache, url, full, "image/png")
    payload, content_type = fetch_crest_bytes(Page(), url, cache)
    assert payload == full
    assert content_type == "image/png"


def test_extract_omo_team_badge_without_opta_class() -> None:
    html = """
    <html><body>
      <img alt="CA Rosario Central"
           src="https://omo.akamai.opta.net/image.php?h=www.scoresway.com&amp;sport=football&amp;entity=team&amp;description=badges&amp;dimensions=150&amp;id=e8ma1lonj51sqmwy00mwnw1ke" />
    </body></html>
    """
    rows = extract_crest_candidates(html)
    assert len(rows) == 1
    assert rows[0].display_name == "CA Rosario Central"
    assert rows[0].contestant_id == "e8ma1lonj51sqmwy00mwnw1ke"
    assert "omo.akamai.opta.net" in rows[0].image_url
