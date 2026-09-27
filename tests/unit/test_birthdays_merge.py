"""T007 — merge dateOfBirth onto existing plantel rows."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.scraping.store.players_layout import (
    apply_birthdays,
    extract_birthday_index,
    parse_squads_payload,
)

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "squads"


def _plantel() -> dict:
    return parse_squads_payload((_FIXTURES / "players_no_dob.jsonp").read_text(encoding="utf-8"))


def _person_ids(payload: dict) -> list[str]:
    ids: list[str] = []
    for squad in payload["squad"]:
        for person in squad["person"]:
            ids.append(person["id"])
    return ids


def test_dual_club_id_gets_same_date_on_both_rows() -> None:
    plantel = _plantel()
    dates = {"player-loan": "2001-04-12"}
    enriched = apply_birthdays(plantel, dates)
    dobs = [
        person["dateOfBirth"]
        for squad in enriched["squad"]
        for person in squad["person"]
        if person["id"] == "player-loan"
    ]
    assert dobs == ["2001-04-12", "2001-04-12"]


def test_merge_does_not_add_persons() -> None:
    plantel = _plantel()
    before = _person_ids(plantel)
    enriched = apply_birthdays(
        plantel,
        {
            "player-loan": "2001-04-12",
            "player-only-in-teams": "1990-01-01",
        },
    )
    assert _person_ids(enriched) == before
    all_ids = set(_person_ids(enriched))
    assert "player-only-in-teams" not in all_ids


def test_merge_does_not_write_age() -> None:
    plantel = _plantel()
    plantel["squad"][0]["person"][0]["age"] = 24
    enriched = apply_birthdays(plantel, {"player-loan": "2001-04-12"})
    for squad in enriched["squad"]:
        for person in squad["person"]:
            assert "age" not in person or person["id"] != "player-loan"
            if person["id"] == "player-loan":
                assert "age" not in person
            assert person.get("age") != 24 or "dateOfBirth" not in person


def test_invalid_iso_is_ignored() -> None:
    payload = {
        "squad": [
            {
                "contestantId": "club-alpha",
                "tournamentCalendarStartDate": "2025-01-23Z",
                "person": [
                    {"id": "p-bad", "type": "player", "dateOfBirth": "not-a-date"},
                    {"id": "p-month", "type": "player", "dateOfBirth": "2001-13-01"},
                    {"id": "p-future", "type": "player", "dateOfBirth": "2026-06-01"},
                    {"id": "p-ok", "type": "player", "dateOfBirth": "2001-04-12"},
                ],
            }
        ]
    }
    index = extract_birthday_index(payload)
    assert index == {"p-ok": "2001-04-12"}


def test_apply_leaves_unmapped_ids_without_date() -> None:
    plantel = _plantel()
    enriched = apply_birthdays(plantel, {"player-loan": "2001-04-12"})
    gap = [
        person
        for squad in enriched["squad"]
        for person in squad["person"]
        if person["id"] == "player-gap"
    ]
    assert gap
    assert "dateOfBirth" not in gap[0]
    dumped = json.dumps(enriched)
    assert "age" not in dumped or '"age"' not in dumped
