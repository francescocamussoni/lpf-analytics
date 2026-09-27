"""Unit tests for Player Stats season year parsing and dropdown filtering."""

from __future__ import annotations

from pathlib import Path

import pytest

from lpf.scraping.capture.player_stats import (
    BirthdaysCaptureError,
    CrestsCaptureError,
    SeasonOption,
    SquadsCaptureError,
    SupportCaptureError,
    build_player_stats_url,
    filter_season_options,
    parse_torneo_year,
    player_stats_url_from_competition_url,
    player_stats_url_from_links,
    season_options_from_select,
    season_page_url,
    teams_season_url,
    teams_url_from_player_stats_url,
)
from lpf.scraping.settings import build_settings

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_parse_torneo_year_none_means_all_seasons() -> None:
    assert parse_torneo_year(None) is None


def test_parse_torneo_year_bare_year() -> None:
    assert parse_torneo_year("2026") == 2026
    assert parse_torneo_year(" 2025 ") == 2025


def test_parse_torneo_year_from_slug() -> None:
    assert parse_torneo_year("liga-profesional-argentina-2026") == 2026
    assert parse_torneo_year("liga-profesional-argentina-2025") == 2025


def test_parse_torneo_year_last_token_wins() -> None:
    assert parse_torneo_year("liga-profesional-argentina-2025-2026") == 2026


def test_parse_torneo_year_rejects_unparseable() -> None:
    with pytest.raises(ValueError, match="four-digit year"):
        parse_torneo_year("not-a-year")
    with pytest.raises(ValueError, match="four-digit year"):
        parse_torneo_year("")


def test_season_options_from_select_keeps_four_digit_labels() -> None:
    raw = [
        {"text": "Season", "value": ""},
        {"text": "2026", "value": "/en_GB/soccer/liga-profesional-argentina-2026/abc123/player-stats"},
        {"text": "2025", "value": "/en_GB/soccer/liga-profesional-argentina-2025/def456/player-stats"},
        {"text": "2026", "value": "duplicate"},
    ]
    options = season_options_from_select(raw)
    assert [o.year for o in options] == [2026, 2025]
    assert options[0].value.endswith("player-stats")


def test_filter_season_options_all_and_one_year() -> None:
    options = [
        SeasonOption(2026, "2026", "v26"),
        SeasonOption(2025, "2025", "v25"),
    ]
    assert filter_season_options(options, None) == options
    assert filter_season_options(options, 2025) == [options[1]]
    assert filter_season_options(options, 2024) == []


def test_build_player_stats_url_does_not_hardcode_tournament_id() -> None:
    url = build_player_stats_url("liga-profesional-argentina-2026", "discoveredid99")
    assert "discoveredid99" in url
    assert url.endswith("/player-stats")
    assert "8v84l9nq" not in url


def test_teams_url_from_player_stats_url() -> None:
    src = (
        "https://www.scoresway.com/en_GB/soccer/"
        "liga-profesional-argentina-2026/xyz789/player-stats"
    )
    out = teams_url_from_player_stats_url(src)
    assert out.endswith("/xyz789/teams")
    assert "player-stats" not in out


def test_player_stats_url_from_competition_url_rewrites_tab() -> None:
    src = (
        "https://www.scoresway.com/en_GB/soccer/"
        "liga-profesional-argentina-2026/xyz789/fixtures"
    )
    out = player_stats_url_from_competition_url(src)
    assert out is not None
    assert out.endswith("/xyz789/player-stats")
    assert "fixtures" not in out


def test_player_stats_url_from_links_picks_allowlisted(
    tmp_path: Path,
) -> None:
    rules = build_settings(data_dir=tmp_path).load_competition_rules()
    hrefs = [
        "https://www.scoresway.com/en_GB/soccer/copa-argentina-2026/copa1/results",
        "https://www.scoresway.com/en_GB/soccer/"
        "liga-profesional-argentina-2026/liveid42/teams",
    ]
    url = player_stats_url_from_links(hrefs, rules)
    assert url is not None
    assert "liveid42" in url
    assert url.endswith("/player-stats")
    assert "copa1" not in url


def test_support_capture_errors_are_distinct() -> None:
    assert issubclass(SquadsCaptureError, SupportCaptureError)
    assert issubclass(CrestsCaptureError, SupportCaptureError)
    assert issubclass(BirthdaysCaptureError, SupportCaptureError)
    assert SquadsCaptureError is not CrestsCaptureError
    assert BirthdaysCaptureError is not SquadsCaptureError


def test_t007_fixtures_exist_and_are_usable() -> None:
    jsonp = (_FIXTURES / "squads" / "squads_2026.jsonp").read_text(encoding="utf-8")
    assert jsonp.startswith("W")
    assert '"contestantId"' in jsonp
    html = (_FIXTURES / "crests" / "player_stats_ranking.html").read_text(encoding="utf-8")
    assert "Opta-Image-Team-Medium" in html or "Opta-Image-Team" in html
    png = (_FIXTURES / "crests" / "sample_crest.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_season_page_url_rewrites_dropdown_path() -> None:
    option = SeasonOption(
        year=2026,
        label="2026",
        value="/en_GB/soccer/liga-profesional-argentina-2026/aaa/player-stats",
    )
    url = season_page_url(option)
    assert url == (
        "https://www.scoresway.com/en_GB/soccer/"
        "liga-profesional-argentina-2026/aaa/player-stats"
    )


def test_season_page_url_none_when_value_is_just_the_year() -> None:
    option = SeasonOption(year=2026, label="2026", value="2026")
    assert season_page_url(option) is None


def test_teams_season_url_rewrites_player_stats_to_teams() -> None:
    option = SeasonOption(
        year=2025,
        label="2025",
        value="/en_GB/soccer/liga-profesional-argentina-2025/discoveredid99/player-stats",
    )
    url = teams_season_url(option)
    assert url is not None
    assert url.endswith("/discoveredid99/teams")
    assert "player-stats" not in url
    assert "8v84l9nq" not in url


def test_teams_season_url_none_when_value_is_just_the_year() -> None:
    option = SeasonOption(year=2025, label="2025", value="2025")
    assert teams_season_url(option) is None


def test_parse_torneo_year_unchanged_with_birthdays_helper_present() -> None:
    assert parse_torneo_year(None) is None
    assert parse_torneo_year("2025") == 2025
    assert parse_torneo_year("liga-profesional-argentina-2026") == 2026


def test_t005_birthday_fixtures_exist() -> None:
    jsonp = (_FIXTURES / "squads" / "players_no_dob.jsonp").read_text(encoding="utf-8")
    assert "dateOfBirth" not in jsonp
    rich = (_FIXTURES / "squads" / "club" / "club_rich.json").read_text(encoding="utf-8")
    poor = (_FIXTURES / "squads" / "club" / "club_poor.json").read_text(encoding="utf-8")
    assert "dateOfBirth" in rich
    assert "dateOfBirth" not in poor
