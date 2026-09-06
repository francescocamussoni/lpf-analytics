"""Unit tests for perspective resolution (FR-003, FR-004)."""

from __future__ import annotations

from events_scrapper.domain.perspectives import perspectives_for_match


def test_no_filter_returns_both_mirror_perspectives() -> None:
    result = perspectives_for_match("rosario-central", "banfield", None)
    assert result == [
        ("rosario-central", "banfield"),
        ("banfield", "rosario-central"),
    ]


def test_single_team_filter_returns_one_perspective() -> None:
    result = perspectives_for_match(
        "rosario-central",
        "banfield",
        {"rosario-central"},
    )
    assert result == [("rosario-central", "banfield")]


def test_both_teams_in_filter_returns_mirror() -> None:
    result = perspectives_for_match(
        "rosario-central",
        "banfield",
        {"rosario-central", "banfield"},
    )
    assert result == [
        ("rosario-central", "banfield"),
        ("banfield", "rosario-central"),
    ]


def test_neither_team_in_filter_returns_empty() -> None:
    result = perspectives_for_match(
        "rosario-central",
        "banfield",
        {"river-plate"},
    )
    assert result == []


def test_away_team_only_in_filter() -> None:
    result = perspectives_for_match(
        "rosario-central",
        "banfield",
        {"banfield"},
    )
    assert result == [("banfield", "rosario-central")]
