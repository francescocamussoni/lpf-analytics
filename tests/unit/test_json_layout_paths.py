"""Unit tests for team/rival/fecha artifact paths."""

from __future__ import annotations

from pathlib import Path

from events_scrapper.config import build_settings
from events_scrapper.store.json_layout import (
    is_legacy_date_layout,
    is_perspective_layout,
    is_perspective_layout_without_date,
    legacy_date_artifact_paths,
    legacy_date_relative_artifact_paths,
    match_artifact_paths,
    relative_artifact_paths,
)

KICKOFF = "2025-03-10"


def test_match_artifact_paths_team_rival_fecha_layout(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path / "data")
    events_path, raw_path = match_artifact_paths(
        settings,
        "liga-profesional-argentina-2025",
        "rosario-central",
        "banfield",
        KICKOFF,
        "match123",
    )
    assert events_path == (
        tmp_path
        / "data"
        / "events"
        / "liga-profesional-argentina-2025"
        / "rosario-central"
        / "banfield"
        / KICKOFF
        / "match123.events.json"
    )
    assert raw_path == (
        tmp_path
        / "data"
        / "raw"
        / "liga-profesional-argentina-2025"
        / "rosario-central"
        / "banfield"
        / KICKOFF
        / "match123.matchevent.json"
    )


def test_relative_artifact_paths_under_data_dir(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path / "data")
    events_relpath, raw_relpath = relative_artifact_paths(
        settings,
        "liga-test",
        "team-a",
        "team-b",
        KICKOFF,
        "xyz",
    )
    assert (
        events_relpath
        == f"events/liga-test/team-a/team-b/{KICKOFF}/xyz.events.json"
    )
    assert raw_relpath == f"raw/liga-test/team-a/team-b/{KICKOFF}/xyz.matchevent.json"


def test_legacy_date_paths_preserved_for_transition(tmp_path: Path) -> None:
    settings = build_settings(data_dir=tmp_path / "data")
    events_path, raw_path = legacy_date_artifact_paths(
        settings,
        "liga-test",
        KICKOFF,
        "xyz",
    )
    assert KICKOFF in str(events_path)
    events_relpath, raw_relpath = legacy_date_relative_artifact_paths(
        settings,
        "liga-test",
        KICKOFF,
        "xyz",
    )
    assert events_relpath == f"events/liga-test/{KICKOFF}/xyz.events.json"


def test_layout_detection_helpers() -> None:
    assert is_legacy_date_layout(("liga", "2025-03-10", "m1.events.json"))
    assert is_perspective_layout_without_date(
        ("liga", "team-a", "team-b", "m1.events.json")
    )
    assert is_perspective_layout(
        ("liga", "team-a", "team-b", "2025-03-10", "m1.events.json")
    )
    assert not is_perspective_layout(
        ("liga", "team-a", "team-b", "m1.events.json")
    )
