"""Expected-goals model fitting on the full event dataset."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

from lpf.analytics.analysis.base import BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import GOAL_X, GOAL_Y
from lpf.analytics.types import XGModelMetricsDict
from lpf.core.coverage import CoverageSummary

MIN_SHOTS = 100
FEATURE_NAMES = ("distance", "angle", "body_part_head", "fast_break")


class XGModelAnalyzer(BaseAnalyzer):
    """
    Collect shot features and fit a logistic-regression xG model.

    Adaptation Notes
    ----------------
    Reference: ``Soccermatics/2_models/2_fitting_xg_model/plot_xGModelFit.ipynb``
    (StatsBomb data via ``Sbopen``). Features: distance to goal, shot angle,
    body part (head vs foot), and fast-break flag. StatsBomb ``shot.statsbomb_xg``
    is not available in Opta F24; Argentina-specific coefficients are learned here
    via ``LogisticRegression`` on the full Liga Profesional dataset.
    """

    def run(self, events: list[CanonicalEvent], **kwargs: Any):  # type: ignore[override]
        """Training is exposed via ``fit()`` rather than ``run()``."""
        raise NotImplementedError("Use fit() to train the xG model")

    def collect_shots(self, all_events: list[CanonicalEvent]) -> pd.DataFrame:
        """
        Extract shot features and labels from canonical events.

        Parameters
        ----------
        all_events : list[CanonicalEvent]
            Canonical events for a single match (or any batch of events).

        Returns
        -------
        pd.DataFrame
            One row per shot with feature columns and a ``goal`` label.

        """
        rows: list[dict[str, float | int | bool]] = []
        for event in all_events:
            if event.type_name != "shot":
                continue
            distance, angle, body_part_head, fast_break = self._feature_vector(event)
            rows.append(
                {
                    "distance": distance,
                    "angle": angle,
                    "body_part_head": body_part_head,
                    "fast_break": fast_break,
                    "goal": int(event.outcome == "goal"),
                }
            )
        return pd.DataFrame(rows)

    def fit(
        self,
        match_batches: list[tuple[list[CanonicalEvent], str]],
        *,
        coverage: CoverageSummary,
        random_state: int = 42,
    ) -> tuple[LogisticRegression, XGModelMetricsDict]:
        """
        Fit a logistic-regression xG model on all available shot data.

        Parameters
        ----------
        match_batches : list[tuple[list[CanonicalEvent], str]]
            Full event lists per match paired with ``match_id`` for grouped splitting.
        coverage : CoverageSummary
            Aggregated delivery coverage for the full dataset (no subsetting).
        random_state : int, optional
            Seed for the train/test split and model fitting.

        Returns
        -------
        model : LogisticRegression
            Fitted estimator compatible with ``ModelXGStrategy``.
        metrics : XGModelMetricsDict
            Hold-out evaluation metrics and feature importances.

        Raises
        ------
        RuntimeError
            If fewer than ``MIN_SHOTS`` shot events are available.

        """
        frames: list[pd.DataFrame] = []
        for events, match_id in match_batches:
            frame = self.collect_shots(events)
            if frame.empty:
                continue
            frame = frame.copy()
            frame["match_id"] = match_id
            frames.append(frame)

        if not frames:
            raise RuntimeError(
                f"Insufficient shot data for xG model fitting: found 0 shots, "
                f"minimum required is {MIN_SHOTS}"
            )

        shots_df = pd.concat(frames, ignore_index=True)
        if len(shots_df) < MIN_SHOTS:
            raise RuntimeError(
                f"Insufficient shot data for xG model fitting: found {len(shots_df)} shots, "
                f"minimum required is {MIN_SHOTS}"
            )

        features = shots_df[list(FEATURE_NAMES)].to_numpy(dtype=float)
        labels = shots_df["goal"].to_numpy(dtype=int)
        groups = shots_df["match_id"].to_numpy()

        splitter = GroupShuffleSplit(
            n_splits=1,
            test_size=0.2,
            random_state=random_state,
        )
        train_idx, test_idx = next(splitter.split(features, labels, groups))

        model = LogisticRegression(max_iter=1000, random_state=random_state)
        model.fit(features[train_idx], labels[train_idx])

        test_proba = model.predict_proba(features[test_idx])[:, 1]
        y_test = labels[test_idx]

        auc = float(roc_auc_score(y_test, test_proba)) if len(np.unique(y_test)) > 1 else 0.5
        brier = float(brier_score_loss(y_test, test_proba))
        importances = self._feature_importances(model)

        metrics = XGModelMetricsDict(
            auc_roc=auc,
            brier_score=brier,
            feature_importances=importances,
            n_shots_train=len(train_idx),
            n_shots_test=len(test_idx),
            coverage=coverage,
        )
        return model, metrics

    @staticmethod
    def _feature_vector(event: CanonicalEvent) -> tuple[float, float, int, int]:
        distance = math.hypot(event.x - GOAL_X, event.y - GOAL_Y)
        angle = math.atan2(abs(event.y - GOAL_Y), max(GOAL_X - event.x, 0.01))
        body_part_head = 1 if event.body_part == "head" else 0
        fast_break = 1 if event.fast_break else 0
        return distance, angle, body_part_head, fast_break

    @staticmethod
    def _feature_importances(model: LogisticRegression) -> dict[str, float]:
        coefficients = np.abs(model.coef_[0])
        total = float(coefficients.sum()) or 1.0
        return {
            name: float(value / total)
            for name, value in zip(FEATURE_NAMES, coefficients, strict=True)
        }
