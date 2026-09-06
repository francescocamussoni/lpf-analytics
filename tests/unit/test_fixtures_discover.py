"""Unit tests for fixture discovery response parsing."""

from __future__ import annotations

from unittest.mock import MagicMock

from playwright.sync_api import Error as PlaywrightError

from events_scrapper.discover.fixtures import _parse_match_list_payload


def test_parse_match_list_payload_ignores_navigated_away_response() -> None:
    response = MagicMock()
    response.url = "https://api.performfeeds.com/soccerdata/match/foo"
    response.status = 200
    response.text.side_effect = PlaywrightError(
        "Response body is not available for a response that was navigated away from"
    )

    assert _parse_match_list_payload(response) == []


def test_parse_match_list_payload_parses_jsonp_matches() -> None:
    payload = {
        "match": [
            {"matchInfo": {"id": "m1"}},
            {"matchInfo": {"id": "m2"}},
            "skip-me",
        ]
    }
    body = f"callback({__import__('json').dumps(payload)})"

    response = MagicMock()
    response.url = "https://api.performfeeds.com/soccerdata/match/foo"
    response.status = 200
    response.text.return_value = body

    matches = _parse_match_list_payload(response)
    assert [item["matchInfo"]["id"] for item in matches] == ["m1", "m2"]
