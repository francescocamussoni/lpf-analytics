"""Unit tests for --season filtering during discovery."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from lpf.scraping.discover.competitions import (
    TournamentCandidate,
    expand_candidates_with_seasons,
)
from lpf.scraping.settings import build_settings


def test_expand_candidates_filters_by_edition_slug(tmp_path: Path) -> None:
    rules = build_settings(data_dir=tmp_path).load_competition_rules()
    base = TournamentCandidate(
        slug="liga-profesional-argentina",
        source_tournament_id="base-id",
        display_name="Liga Profesional Argentina",
        label_family="liga_profesional",
        source_url="https://example.com",
    )
    editions = [
        TournamentCandidate(
            slug="liga-profesional-argentina-2025",
            source_tournament_id="id-2025",
            display_name="Liga Profesional Argentina 2025",
            label_family="liga_profesional",
            source_url="https://example.com/2025",
        ),
        TournamentCandidate(
            slug="liga-profesional-argentina-2026",
            source_tournament_id="id-2026",
            display_name="Liga Profesional Argentina 2026",
            label_family="liga_profesional",
            source_url="https://example.com/2026",
        ),
    ]
    page = MagicMock()

    with patch(
        "lpf.scraping.discover.competitions.discover_season_editions",
        return_value=editions,
    ):
        filtered = expand_candidates_with_seasons(
            page,
            [base],
            rules,
            season_filter="liga-profesional-argentina-2026",
        )

    assert len(filtered) == 1
    assert filtered[0].slug == "liga-profesional-argentina-2026"
