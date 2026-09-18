"""US4: danger-pass window, possession, and uniqueness (T024)."""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.analysis.danger_passes import danger_pass_origins
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def _configure_fixtures(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def _match_events() -> tuple[list, str]:
    loader = DataLoader.get_instance()
    matches = loader.find_matches(
        "pass-heatmap-torneo",
        "home-fc",
        rival="away-fc",
        kickoff_date="2026-06-10",
    )
    meta = matches[0]
    events = loader.load_full_match_events(meta)
    club_id = loader.team_id_for_match(meta, "home-fc")
    return events, club_id


def test_five_second_pass_enters_twenty_second_and_rival_and_failed_out() -> None:
    events, club_id = _match_events()
    danger = danger_pass_origins(events, club_id)
    ids = {event.event_id for event in danger}
    assert "ph-danger-5s" in ids
    assert "ph-20s" not in ids
    assert "ph-interrupted-pass" not in ids
    assert "ph-failed-window" not in ids
    assert "ph-period-pass" not in ids
    assert "ph-open-fail" not in ids


def test_multi_shot_possession_counts_pass_once() -> None:
    events, club_id = _match_events()
    danger = danger_pass_origins(events, club_id)
    multi = [event for event in danger if event.event_id == "ph-multishot-pass"]
    assert len(multi) == 1
    assert len(danger) == 2
