"""Coverage footer on analysis figures (T070 / FR-015a)."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from matplotlib.figure import Figure

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.viz.style import (
    DEFAULT_STYLE,
    add_coverage_footer,
    format_coverage_footer,
)
from lpf.core.coverage import CoverageSummary


def test_format_coverage_footer_includes_all_four_counts():
    text = format_coverage_footer(
        CoverageSummary(complete=12, partial=1, missing=0, unknown=2, total=15)
    )
    assert text == (
        "Coverage: 12 complete, 1 partial, 0 missing, 2 unknown (15 total)"
    )


def test_add_coverage_footer_writes_left_aligned_text():
    fig = Figure()
    coverage = CoverageSummary(complete=1, partial=1, missing=1, unknown=2, total=5)
    add_coverage_footer(fig, coverage)
    texts = [artist.get_text() for artist in fig.texts]
    assert format_coverage_footer(coverage) in texts


def test_datasource_label_includes_coverage_when_provided():
    fig = Figure()
    coverage = CoverageSummary(complete=2, partial=0, missing=0, unknown=0, total=2)
    DEFAULT_STYLE.add_datasource_label(fig, coverage=coverage)
    texts = [artist.get_text() for artist in fig.texts]
    assert any("Source: Opta" in text for text in texts)
    assert format_coverage_footer(coverage) in texts


def test_datasource_label_omits_coverage_when_absent():
    fig = Figure()
    DEFAULT_STYLE.add_datasource_label(fig)
    texts = [artist.get_text() for artist in fig.texts]
    assert not any(text.startswith("Coverage:") for text in texts)


@pytest.fixture(autouse=True)
def setup_loader(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()
    plt.close("all")


def test_multi_match_shots_figure_has_coverage_footer():
    fig, stats = lpf.analytics.plot_shots(
        equipo="alpha-fc", torneo="coverage-mix-torneo"
    )
    footer = format_coverage_footer(stats["coverage"])
    assert footer in [artist.get_text() for artist in fig.texts]
    assert stats["coverage"].total > 1
    plt.close(fig)


def test_radar_figure_has_coverage_footer():
    fig, stats = lpf.analytics.plot_radar(torneo="test-torneo")
    footer = format_coverage_footer(stats["coverage"])
    assert footer in [artist.get_text() for artist in fig.texts]
    plt.close(fig)
