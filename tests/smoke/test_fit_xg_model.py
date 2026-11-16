"""Smoke tests for fit_xg_model."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from sklearn.pipeline import Pipeline

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


def _write_xg_fixture(data_root: Path, n_matches: int = 5, shots_per_match: int = 25) -> None:
    """Create a minimal dataset with enough shots to train an xG model."""
    for index in range(n_matches):
        match_id = f"xg_match_{index:03d}"
        kickoff_date = f"2026-01-{index + 1:02d}"
        events = [
            {
                "event_id": f"{index}00000001",
                "seq": 0,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "type_name": None,
                "team_id": "team-home-001",
                "player_id": None,
                "x": 0.0,
                "y": 0.0,
                "qualifiers": [{"id": 1, "qualifierId": 130, "value": "4"}],
            },
            {
                "event_id": f"{index}00000002",
                "seq": 0,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "type_name": None,
                "team_id": "team-away-001",
                "player_id": None,
                "x": 0.0,
                "y": 0.0,
                "qualifiers": [],
            },
        ]
        for shot_index in range(shots_per_match):
            is_goal = shot_index % 5 == 0
            events.append(
                {
                    "event_id": f"{index}{shot_index:07d}",
                    "seq": shot_index + 1,
                    "period": 1,
                    "minute": shot_index,
                    "second": 0,
                    "type_id": 16 if is_goal else 13,
                    "type_name": None,
                    "team_id": "team-home-001",
                    "player_id": f"player-home-{shot_index % 5 + 1:03d}",
                    "x": 70.0 + (shot_index % 15),
                    "y": 30.0 + (shot_index % 35),
                    "qualifiers": [
                        {"id": 10, "qualifierId": 20, "value": None},
                        *(
                            [{"id": 11, "qualifierId": 15, "value": None}]
                            if shot_index % 7 == 0
                            else []
                        ),
                        *(
                            [{"id": 12, "qualifierId": 23, "value": None}]
                            if shot_index % 9 == 0
                            else []
                        ),
                    ],
                }
            )

        payload = {
            "source": "scoresway-matchevent",
            "source_match_id": match_id,
            "source_tournament_id": "test-tournament-id",
            "season_slug": "apertura",
            "anio": "2026",
            "torneo": "apertura",
            "jornada": "fecha-01",
            "kickoff_date": kickoff_date,
            "home_team": "Home Team",
            "away_team": "Away Team",
            "coverage": "complete",
            "events": events,
        }
        path = (
            data_root
            / "events"
            / "2026"
            / "apertura"
            / "home-team"
            / "away-team"
            / "fecha-01"
            / f"{match_id}.events.json"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def xg_fixture_root(tmp_path: Path) -> Path:
    players_src = Path(__file__).resolve().parents[1] / "fixtures" / "players"
    players_dst = tmp_path / "players"
    players_dst.mkdir(parents=True)
    for player_file in players_src.glob("*.json"):
        (players_dst / player_file.name).write_text(
            player_file.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    _write_xg_fixture(tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def setup_config(xg_fixture_root: Path):
    lpf.analytics.configure(data_root=xg_fixture_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_fit_xg_model_returns_model_and_metrics():
    model, metrics = lpf.analytics.fit_xg_model(random_state=42, n_trials=2)
    assert isinstance(model, Pipeline)
    assert isinstance(metrics["auc_roc"], float)
    assert isinstance(metrics["brier_score"], float)
    assert metrics["n_shots_train"] > 0
    assert metrics["n_shots_test"] > 0
    assert metrics["coverage"].complete == 5
    assert metrics["coverage"].total == 5
    assert metrics["coverage"].complete == metrics["coverage"].total
    assert any("distance_m" in name for name in metrics["feature_importances"])
    assert metrics["n_trials"] == 2
    assert 0.0 <= metrics["search_brier"] <= 1.0
    assert metrics["params"]["scale_pos_weight"] == 1
    assert metrics["params"]["learning_rate"] == 0.05


def test_fit_xg_model_reproducible():
    import pandas as pd

    from lpf.analytics.analysis.xg_model import FEATURE_COLUMNS

    model_a, metrics_a = lpf.analytics.fit_xg_model(random_state=7, n_trials=2)
    model_b, metrics_b = lpf.analytics.fit_xg_model(random_state=7, n_trials=2)
    assert metrics_a["params"] == metrics_b["params"]
    row = pd.DataFrame(
        [
            {
                "distance_m": 18.0,
                "open_deg": 20.0,
                "minute": 40,
                "is_home": 1,
                "situation": "open_play",
                "body_part_detail": "right_foot",
                "last_action": "pass",
            }
        ],
        columns=list(FEATURE_COLUMNS),
    )
    np.testing.assert_allclose(model_a.predict_proba(row), model_b.predict_proba(row))


def test_fit_xg_model_rejects_subsetting_args():
    with pytest.raises(TypeError):
        lpf.analytics.fit_xg_model(equipo="home-team")  # type: ignore[call-arg]


def test_fit_xg_model_auc_is_float():
    _, metrics = lpf.analytics.fit_xg_model(random_state=42, n_trials=2)
    assert isinstance(metrics["auc_roc"], float)


def test_fit_xg_model_insufficient_shots_raises(xg_fixture_root: Path):
    sparse_root = xg_fixture_root / "sparse"
    sparse_root.mkdir()
    players_dst = sparse_root / "players"
    players_dst.mkdir()
    for player_file in (xg_fixture_root / "players").glob("*.json"):
        (players_dst / player_file.name).write_text(
            player_file.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    _write_xg_fixture(sparse_root, n_matches=1, shots_per_match=10)

    lpf.analytics.configure(data_root=sparse_root)
    DataLoader.get_instance().clear_cache()

    with pytest.raises(RuntimeError, match="Insufficient shot data"):
        lpf.analytics.fit_xg_model(random_state=42)
