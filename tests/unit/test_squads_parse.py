"""T010 — Parse ``soccerdata/squads`` bodies (JSON, JSONP; empty squad invalid)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.scraping.store.players_layout import parse_squads_payload

_FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "squads" / "squads_2026.jsonp"
)


def test_parse_plain_json_squads() -> None:
    raw = json.dumps(
        {
            "squad": [
                {"contestantId": "t1", "person": [{"id": "p1", "matchName": "X"}]}
            ]
        }
    )
    payload = parse_squads_payload(raw)
    assert len(payload["squad"]) == 1
    assert payload["squad"][0]["contestantId"] == "t1"


def test_parse_jsonp_squads() -> None:
    raw = 'Wdeadbeef({"squad":[{"contestantId":"t2","person":[]}]})'
    payload = parse_squads_payload(raw)
    assert payload["squad"][0]["contestantId"] == "t2"


def test_parse_fixture_jsonp() -> None:
    payload = parse_squads_payload(_FIXTURE.read_text(encoding="utf-8"))
    assert len(payload["squad"]) == 2
    ids = {row["contestantId"] for row in payload["squad"]}
    assert "contestant-gimnasia-mendoza" in ids


def test_empty_squad_is_invalid() -> None:
    with pytest.raises(ValueError, match="squad"):
        parse_squads_payload('{"squad": []}')


def test_missing_squad_is_invalid() -> None:
    with pytest.raises(ValueError, match="squad"):
        parse_squads_payload('{"competition": "LPF"}')


def test_illegible_body_is_invalid() -> None:
    with pytest.raises(ValueError):
        parse_squads_payload("not-json-or-jsonp")
