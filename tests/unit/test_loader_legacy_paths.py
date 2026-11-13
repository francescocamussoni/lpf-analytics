"""Non-canonical event paths are skipped with a warning (T052 / R4)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


def _write_events(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"events": []}), encoding="utf-8")


def test_find_matches_skips_legacy_layouts_with_warning(
    tmp_path: Path,
    sample_events_file: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    root = tmp_path / "data"
    events = root / "events"
    canonical = (
        events
        / "2026"
        / "apertura"
        / "home-team"
        / "away-team"
        / "fecha-01"
        / "test_match_001.events.json"
    )
    canonical.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(sample_events_file, canonical)
    dated = (
        events
        / "test-torneo"
        / "home-team"
        / "away-team"
        / "2026-01-01"
        / "dated.events.json"
    )
    _write_events(dated)

    four_seg = events / "test-torneo" / "home-team" / "away-team" / "old.events.json"
    three_seg = events / "test-torneo" / "2026-01-01" / "legacy.events.json"
    _write_events(four_seg)
    _write_events(three_seg)

    lpf.analytics.configure(data_root=root)
    caplog.set_level("WARNING", logger="lpf.analytics.data.loader")

    matches = DataLoader.get_instance().find_matches()

    assert [m.match_id for m in matches] == ["test_match_001"]
    assert "4 segments" in caplog.text
    assert "3 segments" in caplog.text
    assert "5 segments" in caplog.text
    assert "dated.events.json" in caplog.text
    assert "old.events.json" in caplog.text
    assert "legacy.events.json" in caplog.text


def test_find_matches_skips_unrecognised_segment_counts(
    tmp_path: Path,
    sample_events_file: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    root = tmp_path / "data"
    events = root / "events"
    canonical = (
        events
        / "2026"
        / "apertura"
        / "home-team"
        / "away-team"
        / "fecha-01"
        / "test_match_001.events.json"
    )
    canonical.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(sample_events_file, canonical)
    extra = (
        events
        / "test-torneo"
        / "home-team"
        / "away-team"
        / "2026-01-01"
        / "extra"
        / "nested.events.json"
    )
    _write_events(extra)

    lpf.analytics.configure(data_root=root)
    caplog.set_level("WARNING", logger="lpf.analytics.data.loader")

    matches = DataLoader.get_instance().find_matches()

    assert [m.match_id for m in matches] == ["test_match_001"]
    assert "unrecognised layout" in caplog.text
    assert "nested.events.json" in caplog.text
