"""T013 — club squads capture merge with injected page/fetch (no Scoresway)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lpf.core.paths import players_file
from lpf.scraping.capture.birthdays import (
    ClubRef,
    capture_birthdays_from_page,
    capture_club_payloads_from_page,
    club_matches_equipo,
    club_refs_from_hrefs,
    effective_workers,
    process_birthdays_year,
)
from lpf.scraping.capture.player_stats import SeasonOption
from lpf.scraping.store.players_layout import (
    choose_richest_squads,
    parse_squads_payload,
    persist_squads_year,
)

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "squads"
_OPTION = SeasonOption(
    year=2025,
    label="2025",
    value="/en_GB/soccer/liga-profesional-argentina-2025/aaa/player-stats",
)
_ALPHA = ClubRef(
    contestant_id="club-alpha",
    club_slug="ca-alpha-fc",
    href="https://www.scoresway.com/en_GB/soccer/liga-profesional-argentina-2025/aaa/teams/ca-alpha-fc/club-alpha",
)
_BETA = ClubRef(
    contestant_id="club-beta",
    club_slug="ca-beta-fc",
    href="https://www.scoresway.com/en_GB/soccer/liga-profesional-argentina-2025/aaa/teams/ca-beta-fc/club-beta",
)


def _plantel() -> dict[str, Any]:
    return parse_squads_payload((_FIXTURES / "players_no_dob.jsonp").read_text(encoding="utf-8"))


def _rich() -> dict[str, Any]:
    return json.loads((_FIXTURES / "club" / "club_rich.json").read_text(encoding="utf-8"))


def _poor() -> dict[str, Any]:
    return json.loads((_FIXTURES / "club" / "club_poor.json").read_text(encoding="utf-8"))


def _beta_rich() -> dict[str, Any]:
    return {
        "squad": [
            {
                "contestantId": "club-beta",
                "contestantName": "Beta FC",
                "tournamentCalendarStartDate": "2025-01-23Z",
                "person": [
                    {
                        "id": "player-loan",
                        "matchName": "L. Dual",
                        "type": "player",
                        "dateOfBirth": "2001-04-12",
                    },
                    {
                        "id": "player-only-beta",
                        "matchName": "B. Only",
                        "type": "player",
                        "dateOfBirth": "1999-02-02",
                    },
                ],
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


class FakeClubPage:
    def __init__(self, payloads: list[dict[str, Any] | None]) -> None:
        self._payloads = payloads
        self._handlers: list[Any] = []
        self.gotos: list[str] = []

    def on(self, event: str, handler: Any) -> None:
        if event == "response":
            self._handlers.append(handler)

    def goto(self, url: str, **kwargs: Any) -> None:
        self.gotos.append(url)
        for payload in self._payloads:
            response = FakeResponse(payload)
            for handler in self._handlers:
                handler(response)

    def wait_for_timeout(self, ms: int) -> None:
        return None

    def eval_on_selector_all(self, selector: str, script: str) -> list[str]:
        return []


def _seed_plantel(tmp_path: Path, year: int = 2025) -> None:
    persist_squads_year(tmp_path, year, _plantel())


def _fetch(ref: ClubRef) -> dict[str, Any] | None:
    if ref.contestant_id == "club-alpha":
        return choose_richest_squads([_poor(), _rich()])
    if ref.contestant_id == "club-beta":
        return _beta_rich()
    return None


def test_club_refs_parse_ficha_hrefs() -> None:
    refs = club_refs_from_hrefs(
        [
            "/en_GB/soccer/liga-profesional-argentina-2025/aaa/teams/ca-alpha-fc/club-alpha",
            "https://www.scoresway.com/en_GB/soccer/liga-profesional-argentina-2025/aaa/teams/ca-beta-fc/club-beta",
            "/en_GB/soccer/liga-profesional-argentina-2025/aaa/teams/ca-alpha-fc/club-alpha",
            "/en_GB/soccer/liga-profesional-argentina-2025/aaa/player/view/someone",
        ]
    )
    assert [ref.contestant_id for ref in refs] == ["club-alpha", "club-beta"]
    assert refs[0].club_slug == "ca-alpha-fc"


def test_equipo_filter_matches_event_slug() -> None:
    ref = ClubRef("club-alpha", "ca-alpha-fc", "https://example.test/x")
    assert club_matches_equipo(ref, ["alpha-fc"])
    assert not club_matches_equipo(ref, ["rosario-central"])
    assert club_matches_equipo(ref, None)


def test_capture_picks_rich_payload_over_poor() -> None:
    page = FakeClubPage([_poor(), _rich()])
    payloads = capture_club_payloads_from_page(page, "https://example.test/club")
    chosen = choose_richest_squads(payloads)
    assert chosen is not None
    ids = {
        person["id"]
        for squad in chosen["squad"]
        for person in squad["person"]
        if person.get("dateOfBirth")
    }
    assert "player-only-alpha" in ids


def test_two_clubs_dual_id_same_date(tmp_path: Path) -> None:
    _seed_plantel(tmp_path)
    result = capture_birthdays_from_page(
        FakeClubPage([]),
        tmp_path,
        [_OPTION],
        workers=2,
        delay=0.0,
        fetch_club=_fetch,
        clubs_for_year=lambda _opt: [_ALPHA, _BETA],
    )
    assert result.years_written == [2025]
    payload = parse_squads_payload(players_file(tmp_path, 2025).read_text(encoding="utf-8"))
    loan_dobs = [
        person["dateOfBirth"]
        for squad in payload["squad"]
        for person in squad["person"]
        if person["id"] == "player-loan"
    ]
    assert loan_dobs == ["2001-04-12", "2001-04-12"]
    dumped = json.dumps(payload)
    assert '"age"' not in dumped
    raw_alpha = tmp_path / "raw" / "squads" / "club" / "2025" / "club-alpha.json"
    assert raw_alpha.is_file()
    events = tmp_path / "events"
    if events.exists():
        assert list(events.rglob("*.events.json")) == []


def test_process_year_writes_gap_without_inventing(tmp_path: Path) -> None:
    _seed_plantel(tmp_path)
    year_result = process_birthdays_year(
        tmp_path,
        _OPTION,
        [_ALPHA, _BETA],
        _fetch,
        workers=1,
        delay=0.0,
    )
    assert year_result.status == "written"
    payload = parse_squads_payload(players_file(tmp_path, 2025).read_text(encoding="utf-8"))
    gap = [
        person
        for squad in payload["squad"]
        for person in squad["person"]
        if person["id"] == "player-gap"
    ]
    assert gap and "dateOfBirth" not in gap[0]
    assert year_result.without_dob >= 1


def test_effective_workers_clamped_to_four() -> None:
    assert effective_workers(18) == 4
    assert effective_workers(1) == 1
    assert effective_workers(0) == 1
