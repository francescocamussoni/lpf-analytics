"""Resolve storage perspectives (team_slug, rival_slug) for a match."""

from __future__ import annotations


def perspectives_for_match(
    home_team_slug: str,
    away_team_slug: str,
    team_filter: set[str] | None,
) -> list[tuple[str, str]]:
    """
    Return ordered (team_slug, rival_slug) pairs to materialize for a run.

    - No filter: both mirror perspectives.
    - Filter with one club: that club's perspective only.
    - Filter with both clubs: both perspectives (single fetch in capture).
    """
    home = home_team_slug.strip()
    away = away_team_slug.strip()
    if not home or not away:
        return []

    if team_filter is None:
        return [(home, away), (away, home)]

    in_filter_home = home in team_filter
    in_filter_away = away in team_filter
    if in_filter_home and in_filter_away:
        return [(home, away), (away, home)]
    if in_filter_home:
        return [(home, away)]
    if in_filter_away:
        return [(away, home)]
    return []
