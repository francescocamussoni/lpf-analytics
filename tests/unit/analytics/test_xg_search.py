"""The xG booster search stays on the rows it is given."""

from __future__ import annotations

import numpy as np
import pandas as pd

from lpf.analytics.analysis.xg_model import LEARNING_RATE, fit_training_frame


def _shots(
    n_matches: int = 8,
    shots_per_match: int = 16,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    rows: list[dict[str, object]] = []
    labels: list[int] = []
    groups: list[str] = []
    for match in range(n_matches):
        for shot in range(shots_per_match):
            rows.append(
                {
                    "distance_m": 8.0 + (shot % 12) + match * 0.1,
                    "open_deg": 12.0 + (shot % 7) * 4,
                    "minute": shot * 3,
                    "is_home": match % 2,
                    "situation": "open_play" if shot % 5 else "fast_break",
                    "body_part_detail": "right_foot" if shot % 3 else "head",
                    "last_action": "pass" if shot % 2 else "cross",
                }
            )
            labels.append(int(shot % 4 == 0))
            groups.append(f"match-{match}")
    return pd.DataFrame(rows), np.asarray(labels), np.asarray(groups)


def test_same_seed_returns_the_same_booster_and_inner_brier() -> None:
    features, labels, groups = _shots()
    _, first = fit_training_frame(features, labels, groups, random_state=3, n_trials=2)
    _, second = fit_training_frame(features, labels, groups, random_state=3, n_trials=2)

    assert first["params"] == second["params"]
    assert first["search_brier"] == second["search_brier"]
    assert first["n_trials"] == 2
    assert 0.0 <= first["search_brier"] <= 1.0
    assert first["params"]["learning_rate"] == LEARNING_RATE
    assert first["params"]["scale_pos_weight"] == 1
    assert 2 <= first["params"]["max_depth"] <= 6
    assert 1 <= first["params"]["n_estimators"] <= 400
