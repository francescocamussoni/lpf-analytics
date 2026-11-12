"""Zone index, three-decimal rounding, and ThreatSurface JSON."""

from __future__ import annotations

import pytest

from lpf.analytics.models.xt import (
    ThreatSurface,
    format_published,
    round_published,
    zone_index,
)
from lpf.core.coverage import CoverageSummary


def test_zone_index_grid_and_edges() -> None:
    assert zone_index(0.0, 0.0) == 0
    assert zone_index(105.0 / 16.0, 0.0) == 1 * 12 + 0
    assert zone_index(0.0, 68.0 / 12.0) == 1
    assert zone_index(105.0, 68.0) == 15 * 12 + 11
    assert zone_index(15.0 * 105.0 / 16.0, 34.0) // 12 == 15


@pytest.mark.parametrize(
    ("x", "y"),
    [(105.1, 34.0), (40.0, 68.1), (-0.1, 10.0), (10.0, -0.1)],
)
def test_zone_index_rejects_off_pitch(x: float, y: float) -> None:
    assert zone_index(x, y) is None


def test_round_published_is_half_up_three_decimals() -> None:
    assert round_published(0.0005) == 0.001
    assert round_published(-0.0005) == -0.001
    assert round_published(0.0004) == 0.0
    assert round_published(1.2345) == 1.235
    assert format_published(0.0005) == "0.001"
    assert format_published(-0.0005) == "-0.001"


def _surface() -> ThreatSurface:
    zeros = tuple(0.0 for _ in range(192))
    counts = tuple(0 for _ in range(192))
    row = tuple(0.0 for _ in range(192))
    return ThreatSurface(
        xt=zeros,
        move_probability=zeros,
        shot_probability=zeros,
        goal_probability=zeros,
        transition=tuple(row for _ in range(192)),
        move_count=counts,
        shot_count=counts,
        goal_count=counts,
        n_matches=1,
        match_ids=("xt_match_001",),
        n_excluded=1,
        coverage=CoverageSummary(complete=1, partial=1, missing=0, unknown=0, total=2),
    )


def test_version_three_round_trips() -> None:
    surface = _surface()
    restored = ThreatSurface.from_dict(surface.to_dict())
    assert restored.version == 3
    assert restored.iterations == 5
    assert restored.xt == surface.xt
    assert restored.transition == surface.transition
    assert restored.match_ids == ("xt_match_001",)


def test_version_two_payload_raises() -> None:
    payload = _surface().to_dict()
    payload["version"] = 2
    with pytest.raises(ValueError, match="version"):
        ThreatSurface.from_dict(payload)


def test_version_one_payload_raises() -> None:
    payload = {
        "version": 1,
        "xt": [0.0] * 192,
        "g": [0.0] * 192,
        "A": [[0.0] * 192 for _ in range(192)],
        "xg_source": "fallback",
    }
    with pytest.raises(ValueError):
        ThreatSurface.from_dict(payload)
