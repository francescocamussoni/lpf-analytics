"""T008 — choose the club squads payload with the most dateOfBirth values."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.scraping.store.players_layout import choose_richest_squads, count_date_of_birth_fields

_CLUB = Path(__file__).resolve().parents[1] / "fixtures" / "squads" / "club"


def _load(name: str) -> dict:
    return json.loads((_CLUB / name).read_text(encoding="utf-8"))


def test_rich_payload_beats_poor_payload() -> None:
    rich = _load("club_rich.json")
    poor = _load("club_poor.json")
    assert count_date_of_birth_fields(rich) > count_date_of_birth_fields(poor)
    chosen = choose_richest_squads([poor, rich])
    assert chosen is rich
    chosen_rev = choose_richest_squads([rich, poor])
    assert chosen_rev is rich


def test_tie_on_dates_prefers_more_persons() -> None:
    few = {
        "squad": [
            {
                "person": [
                    {"id": "a", "dateOfBirth": "2000-01-01"},
                    {"id": "b"},
                ]
            }
        ]
    }
    many = {
        "squad": [
            {
                "person": [
                    {"id": "a", "dateOfBirth": "2000-01-01"},
                    {"id": "b"},
                    {"id": "c"},
                    {"id": "d"},
                ]
            }
        ]
    }
    assert choose_richest_squads([few, many]) is many


def test_full_tie_prefers_last_payload() -> None:
    first = {"squad": [{"person": [{"id": "a", "dateOfBirth": "2000-01-01"}]}]}
    second = {"squad": [{"person": [{"id": "b", "dateOfBirth": "1999-01-01"}]}]}
    assert choose_richest_squads([first, second]) is second


def test_empty_list_returns_none() -> None:
    assert choose_richest_squads([]) is None
