"""Public analysis results include ``CoverageSummary`` for the resolved scope (T069)."""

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


def _assert_full_coverage(summary: CoverageSummary, *, total: int) -> None:
    assert summary == CoverageSummary(
        complete=total, partial=0, missing=0, unknown=0, total=total
    )


def test_analyze_shots_match_scope_coverage_is_total_one():
    stats = lpf.analytics.analyze_shots(
        equipo="home-team",
        torneo="test-torneo",
        partido="test_match_001",
    )
    _assert_full_coverage(stats["coverage"], total=1)


def test_analyze_shots_tournament_scope_coverage():
    stats = lpf.analytics.analyze_shots(
        equipo="home-team", torneo="test-torneo"
    )
    _assert_full_coverage(stats["coverage"], total=2)


def test_analyze_shots_mixed_coverage_scope():
    stats = lpf.analytics.analyze_shots(
        equipo="alpha-fc", torneo="coverage-mix-torneo"
    )
    assert stats["coverage"] == CoverageSummary(
        complete=1, partial=1, missing=1, unknown=2, total=5
    )


def test_analyze_passes_coverage_is_total_one():
    stats = lpf.analytics.analyze_passes(
        equipo="home-team",
        partido="test_match_001",
        torneo="test-torneo",
    )
    _assert_full_coverage(stats["coverage"], total=1)


def test_analyze_pass_network_coverage_follows_partidos():
    stats = lpf.analytics.analyze_pass_network(
        equipo="home-team",
        partidos=["test_match_001", "test_match_002"],
        torneo="test-torneo",
    )
    _assert_full_coverage(stats["coverage"], total=2)


def test_analyze_pass_heatmap_tournament_coverage():
    stats = lpf.analytics.analyze_pass_heatmap(
        equipo="home-team", torneo="test-torneo"
    )
    _assert_full_coverage(stats["coverage"], total=2)


def test_analyze_radar_tournament_coverage():
    stats = lpf.analytics.analyze_radar(torneo="test-torneo")
    _assert_full_coverage(stats["coverage"], total=2)


def test_analyze_radar_mixed_tournament_includes_unknown_paths():
    stats = lpf.analytics.analyze_radar(torneo="coverage-mix-torneo")
    assert stats["coverage"] == CoverageSummary(
        complete=1, partial=1, missing=1, unknown=3, total=6
    )
