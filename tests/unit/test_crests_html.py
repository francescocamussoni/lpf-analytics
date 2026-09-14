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


def test_candidates_from_squads_payload_uses_opta_cdn() -> None:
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
    assert rows[0].contestant_id == "7tev5pifn8hdy4vlts0coha1b"
