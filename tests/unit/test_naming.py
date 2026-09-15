"""Readable club and season labels."""

from __future__ import annotations

from pathlib import Path

from lpf.analytics.data.team_registry import TeamRegistry
from lpf.analytics.naming import display_name_from_slug, year_from_torneo


def test_year_from_torneo() -> None:
    assert year_from_torneo("liga-profesional-argentina-2026") == 2026
    assert year_from_torneo("test-torneo") is None


def test_display_name_from_slug_fallback() -> None:
    assert display_name_from_slug("rosario-central") == "Rosario Central"
    assert display_name_from_slug("ca-tucuman") == "CA Tucuman"


def test_display_name_for_slug_prefers_club_name(fixture_data_root: Path) -> None:
    import lpf.analytics

    lpf.analytics.configure(data_root=fixture_data_root)
    TeamRegistry.get_instance().clear_cache()
    registry = TeamRegistry.get_instance()
    assert registry.display_name_for_slug("home-team", 2026) == "Home Team"
    assert registry.display_name_for_slug("away-team", 2026) == "Away Team"
    assert registry.display_name_for_slug("unknown-fc", 2026) == "Unknown FC"
