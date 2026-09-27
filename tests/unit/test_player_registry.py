"""Unit tests for PlayerRegistry."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.player_registry import PlayerInfo, PlayerRegistry, parse_date_of_birth


@pytest.fixture(autouse=True)
def reset_registry(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    registry = PlayerRegistry.get_instance()
    registry._cache.clear()
    yield
    registry._cache.clear()


def test_jsonp_parsing_and_load(sample_players_file: Path):
    registry = PlayerRegistry.get_instance()
    registry.load(2026)
    assert "player-home-001" in registry._cache[2026]


def test_get_name_returns_match_name():
    registry = PlayerRegistry.get_instance()
    registry.load(2026)
    assert registry.get_name("player-home-001", year=2026) == "J. Perez"


def test_get_name_last_name_fallback():
    registry = PlayerRegistry.get_instance()
    registry.load(2026)
    info = registry.get_info("player-home-001", year=2026)
    assert info is not None
    assert info.last_name == "Perez"


def test_get_name_raw_id_fallback(caplog):
    caplog.set_level(logging.WARNING)
    registry = PlayerRegistry.get_instance()
    registry.load(2026)
    name = registry.get_name("unknown-player-id", year=2026)
    assert name == "unknown-player-id"
    assert "Could not resolve player_id" in caplog.text


def test_player_info_fields():
    registry = PlayerRegistry.get_instance()
    registry.load(2026)
    info = registry.get_info("player-away-001", year=2026)
    assert info is not None
    assert info.match_name == "M. Lopez"
    assert info.position == "Midfielder"
    assert info.shirt_number == 10
    assert info.team_id == "team-away-001"
    assert info.date_of_birth is None


def test_parse_date_of_birth_and_lookup():
    assert parse_date_of_birth("1998-04-03Z") == date(1998, 4, 3)
    assert parse_date_of_birth("not-a-date") is None
    registry = PlayerRegistry.get_instance()
    registry._cache[2026] = {
        "p1": PlayerInfo(
            match_name="A. Uno",
            last_name="Uno",
            position="Forward",
            shirt_number=9,
            team_id="t",
            date_of_birth=date(1998, 4, 3),
        )
    }
    assert registry.birth_date("p1") == date(1998, 4, 3)
    assert registry.birth_date("missing") is None
