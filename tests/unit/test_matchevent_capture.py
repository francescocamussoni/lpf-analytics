"""Unit tests for matchevent page URL resolution and capture helpers."""

from __future__ import annotations

from events_scrapper.capture.matchevent import matchevent_page_url

MATCH_SUMMARY = (
    "https://www.scoresway.com/en_GB/soccer/liga-profesional-argentina-2025/"
    "3l4bzc8syz1ea2dnv453kp89g/match/view/eyd5v6tl0zgriijlme6c3zklw/match-summary"
)
PLAYER_STATS = (
    "https://www.scoresway.com/en_GB/soccer/liga-profesional-argentina-2025/"
    "3l4bzc8syz1ea2dnv453kp89g/match/view/eyd5v6tl0zgriijlme6c3zklw/player-stats"
)


def test_matchevent_page_url_from_match_summary() -> None:
    assert matchevent_page_url(MATCH_SUMMARY) == PLAYER_STATS


def test_matchevent_page_url_idempotent() -> None:
    assert matchevent_page_url(PLAYER_STATS) == PLAYER_STATS


def test_matchevent_page_url_from_match_stats() -> None:
    url = MATCH_SUMMARY.replace("/match-summary", "/match-stats")
    assert matchevent_page_url(url) == PLAYER_STATS
