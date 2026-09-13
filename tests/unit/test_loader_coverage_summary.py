"""``DataLoader.summarize_coverage`` by resolved scope (T067 / R4 / FR-014c)."""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.core.coverage import CoverageSummary


@pytest.fixture(autouse=True)
def setup_loader(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_tournament_scope_includes_legacy_paths_as_unknown() -> None:
    loader = DataLoader.get_instance()
    summary = loader.summarize_coverage(torneo="coverage-mix-torneo")
    assert summary == CoverageSummary(
        complete=1, partial=1, missing=1, unknown=3, total=6
    )
    assert summary.total == (
        summary.complete + summary.partial + summary.missing + summary.unknown
    )


def test_team_scope_excludes_three_segment_paths() -> None:
    loader = DataLoader.get_instance()
    summary = loader.summarize_coverage(
        equipo="alpha-fc", torneo="coverage-mix-torneo"
    )
    # 4 canonical (incl. no-field unknown) + 4-seg legacy; 3-seg has no team.
    assert summary == CoverageSummary(
        complete=1, partial=1, missing=1, unknown=2, total=5
    )


def test_match_scope_is_total_one() -> None:
    loader = DataLoader.get_instance()
    summary = loader.summarize_coverage(
        equipo="alpha-fc",
        torneo="coverage-mix-torneo",
        partido="cov_partial",
    )
    assert summary == CoverageSummary(
        complete=0, partial=1, missing=0, unknown=0, total=1
    )


def test_partidos_list_selects_subset() -> None:
    loader = DataLoader.get_instance()
    summary = loader.summarize_coverage(
        equipo="alpha-fc",
        torneo="coverage-mix-torneo",
        partidos=["cov_complete", "cov_missing"],
    )
    assert summary == CoverageSummary(
        complete=1, partial=0, missing=1, unknown=0, total=2
    )


def test_existing_test_torneo_is_all_complete() -> None:
    loader = DataLoader.get_instance()
    summary = loader.summarize_coverage(
        equipo="home-team", torneo="test-torneo"
    )
    assert summary.complete == 2
    assert summary.partial == 0
    assert summary.missing == 0
    assert summary.unknown == 0
    assert summary.total == 2
    assert summary.complete == summary.total


def test_canonical_copy_wins_over_legacy_same_id(tmp_path: Path) -> None:
    events = tmp_path / "data" / "events" / "dup-torneo"
    canonical = (
        events / "home-team" / "away-team" / "2026-04-01" / "same_id.events.json"
    )
    legacy = events / "home-team" / "away-team" / "same_id.events.json"
    canonical.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        '{"coverage": "complete", "coverage_reason": null, "events": []}'
    )
    canonical.write_text(payload, encoding="utf-8")
    legacy.write_text(
        '{"coverage": "complete", "coverage_reason": null, "events": []}',
        encoding="utf-8",
    )
    lpf.analytics.configure(data_root=tmp_path / "data")
    summary = DataLoader.get_instance().summarize_coverage(torneo="dup-torneo")
    assert summary == CoverageSummary(
        complete=1, partial=0, missing=0, unknown=0, total=1
    )
