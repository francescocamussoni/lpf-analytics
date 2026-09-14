"""Readable competition labels, dates, and crest paths."""

from __future__ import annotations

from pathlib import Path

from lpf.analytics.data.team_registry import TeamRegistry
from lpf.analytics.viz.labels import (
    build_scope_subtitle,
    crest_path_for_slug,
    display_name_from_slug,
    format_match_date,
    format_torneo_label,
    year_from_torneo,
)


def test_format_torneo_label_liga_profesional() -> None:
    assert (
        format_torneo_label("liga-profesional-argentina-2025")
        == "Liga Profesional Argentina 2025"
    )


def test_format_torneo_label_keeps_small_words() -> None:
    assert format_torneo_label("copa-de-la-liga-2024") == "Copa de la Liga 2024"


def test_format_match_date_spanish_short() -> None:
    assert format_match_date("2025-02-08") == "8 feb 2025"


def test_year_from_torneo() -> None:
    assert year_from_torneo("liga-profesional-argentina-2026") == 2026
    assert year_from_torneo("test-torneo") is None


def test_display_name_from_slug_fallback() -> None:
    assert display_name_from_slug("rosario-central") == "Rosario Central"
    assert display_name_from_slug("ca-tucuman") == "CA Tucuman"


def test_build_scope_subtitle_match_uses_date_not_id() -> None:
    text = build_scope_subtitle(
        torneo="liga-profesional-argentina-2025",
        kickoff_date="2025-02-08",
    )
    assert text == "Liga Profesional Argentina 2025 · 8 feb 2025"
    assert "7h9ri" not in text
    assert "partido" not in text


def test_crest_path_for_slug_finds_png(tmp_path: Path) -> None:
    folder = tmp_path / "crests"
    folder.mkdir()
    image = folder / "rosario-central.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8)
    assert crest_path_for_slug("rosario-central", data_root=tmp_path) == image
    assert crest_path_for_slug("missing-fc", data_root=tmp_path) is None


def test_crest_path_for_slug_matches_official_name_prefix(tmp_path: Path) -> None:
    folder = tmp_path / "crests"
    folder.mkdir()
    image = folder / "ca-rosario-central.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8)
    assert crest_path_for_slug("rosario-central", data_root=tmp_path) == image
    assert crest_path_for_slug("ca-aldosivi", data_root=tmp_path) is None


def test_display_name_for_slug_prefers_club_name(fixture_data_root: Path) -> None:
    import lpf.analytics

    lpf.analytics.configure(data_root=fixture_data_root)
    TeamRegistry.get_instance().clear_cache()
    registry = TeamRegistry.get_instance()
    assert registry.display_name_for_slug("home-team", 2026) == "Home Team"
    assert registry.display_name_for_slug("away-team", 2026) == "Away Team"
    assert registry.display_name_for_slug("unknown-fc", 2026) == "Unknown FC"
