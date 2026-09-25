"""Optional live-corpus checks for plus-minus (T026)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader

pytestmark = pytest.mark.requires_real_data


@pytest.fixture
def real_data_root() -> Path:
    raw = os.environ.get("LPF_DATA_ROOT", "").strip()
    if not raw:
        pytest.skip("LPF_DATA_ROOT is not set")
    root = Path(raw).expanduser()
    events = root / "events"
    if not events.is_dir() or not any(events.rglob("*.events.json")):
        pytest.skip("LPF_DATA_ROOT has no events")
    return root.resolve()


def test_real_torneo_fit_covers_players_with_minutes(real_data_root):
    lpf.analytics.configure(data_root=real_data_root)
    DataLoader.get_instance().clear_cache()
    loader = DataLoader.get_instance()
    torneos = loader.list_torneos()
    assert torneos, "LPF_DATA_ROOT has no tournaments"
    torneo = torneos[0]
    model, metrics = lpf.analytics.fit_plus_minus(torneo=torneo, random_state=42)
    complete = metrics["coverage"].complete
    assert metrics["n_matches"] <= complete
    assert metrics["n_matches"] > 0
    assert metrics["n_segments"] > 0
    with_minutes = {pid for pid, mins in model.minutes.items() if mins > 0}
    assert with_minutes == set(model.ratings)
    table = lpf.analytics.analyze_plus_minus_ranking(model=model)
    assert "equipo" not in table
    assert all(row["minutes"] >= 540.0 for row in table["rows"])
    ratings = [row["rating"] for row in table["rows"]]
    assert ratings == sorted(ratings, reverse=True)
