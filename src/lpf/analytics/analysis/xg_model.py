"""Expected-goals model: shot features and logistic pipeline."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from xgboost import XGBClassifier
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from lpf.analytics.analysis.base import BaseAnalyzer
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import goal_opening_degrees, shot_distance_m
from lpf.analytics.types import XGModelMetricsDict
from lpf.core.coverage import CoverageSummary

MIN_SHOTS = 100
FEATURE_NUMERIC = ("distance_m", "open_deg", "minute", "is_home")
FEATURE_CATEGORICAL = ("situation", "body_part_detail", "last_action")
FEATURE_COLUMNS = FEATURE_NUMERIC + FEATURE_CATEGORICAL

_ON_BALL_TYPES = frozenset(
    {
        "pass",
        "offside_pass",
        "take_on",
        "foul",
        "tackle",
        "interception",
        "turnover",
        "keeper_save",
        "keeper_claim",
        "clearance",
        "shot",
        "keeper_punch",
        "aerial",
        "challenge",
        "ball_recovery",
        "dispossessed",
        "error",
        "keeper_pickup",
        "cross_not_claimed",
        "keeper_smother",
        "ball_touch",
        "other_ball_contact",
        "blocked_pass",
        "attempted_tackle",
        "out",
        "corner_awarded",
    }
)
_REBOUND_TYPES = frozenset({"shot", "keeper_save", "keeper_punch"})
_PASS_TYPES = frozenset({"pass", "offside_pass"})
_NAMED_ACTIONS = {
    "take_on": "take_on",
    "aerial": "aerial",
    "ball_recovery": "ball_recovery",
    "ball_touch": "ball_touch",
    "interception": "interception",
    "tackle": "tackle",
    "clearance": "clearance",
    "foul": "foul",
}


def classify_last_action(previous: CanonicalEvent) -> str:
    """Map the previous on-ball event to a coarse last-action group."""
    if previous.type_name in _REBOUND_TYPES:
        return "rebound"
    if previous.type_name in _PASS_TYPES:
        if previous.cross:
            return "cross"
        if previous.head_pass:
            return "head_pass"
        if previous.through_ball:
            return "through_ball"
        return "pass"
    return _NAMED_ACTIONS.get(previous.type_name, "other")


def annotate_shot_context(
    events: list[CanonicalEvent],
    home_team_id: str | None,
) -> list[CanonicalEvent]:
    """Fill ``last_action`` on shots and ``is_home`` on every event.

    The previous action is the latest on-ball event in the same period.
    Administrative events are skipped. Qualifier 55 is not used: it points
    at the assist, which is not always the action immediately before the shot.
    When ``home_team_id`` is missing, ``last_action`` is still set and
    ``is_home`` stays ``None``.
    """
    ordered = sorted(
        events,
        key=lambda event: (event.period, event.minute, event.second, event.seq),
    )
    last_on_ball: dict[int, CanonicalEvent] = {}
    annotated: list[CanonicalEvent] = []
    for event in ordered:
        last_action = event.last_action
        if event.type_name == "shot":
            previous = last_on_ball.get(event.period)
            last_action = classify_last_action(previous) if previous is not None else "other"
        is_home = None if home_team_id is None else event.team_id == home_team_id
        annotated.append(replace(event, is_home=is_home, last_action=last_action))
        if event.type_name in _ON_BALL_TYPES:
            last_on_ball[event.period] = event
    return annotated


def is_trainable_shot(event: CanonicalEvent) -> bool:
    """Return whether ``event`` is a located, non-own-goal attempt."""
    return event.type_name == "shot" and not event.own_goal and event.located


def shot_body_part(event: CanonicalEvent) -> str:
    """Four-level body part. ``body_part`` itself stays head/foot/other."""
    if event.body_part == "head":
        return "head"
    if event.foot == "left":
        return "left_foot"
    if event.foot == "right":
        return "right_foot"
    return "other"


def shot_feature_row(event: CanonicalEvent) -> dict[str, Any]:
    """Feature dict shared by training and ``ModelXGStrategy``."""
    return {
        "distance_m": shot_distance_m(event.x, event.y),
        "open_deg": goal_opening_degrees(event.x, event.y),
        "minute": event.minute,
        "is_home": int(bool(event.is_home)),
        "situation": event.shot_situation or "open_play",
        "body_part_detail": shot_body_part(event),
        "last_action": event.last_action or "other",
    }


def shot_feature_frame(events: list[CanonicalEvent]) -> pd.DataFrame:
    """Data frame of ``FEATURE_COLUMNS`` in training order."""
    return pd.DataFrame([shot_feature_row(event) for event in events], columns=list(FEATURE_COLUMNS))


def _shot_row(event: CanonicalEvent, match_id: str) -> dict[str, Any]:
    row = shot_feature_row(event)
    row["match_id"] = match_id
    row["goal"] = int(event.outcome == "goal")
    return row


def _home_team_id(loader: Any, meta: Any) -> str | None:
    payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
    home_slug = slugify_team_name(str(payload.get("home_team") or ""))
    if not home_slug:
        return None
    try:
        return loader.team_id_for_match(meta, home_slug)
    except ValueError:
        return None


def collect_shot_frame(loader: Any) -> pd.DataFrame:
    """One row per trainable shot.

    Matches whose home side cannot be resolved are omitted. Each ``match_id``
    is kept once. Events are already annotated by the loader.
    """
    frames: list[pd.DataFrame] = []
    seen: set[str] = set()
    for meta in loader.find_matches():
        if meta.match_id in seen:
            continue
        seen.add(meta.match_id)
        if _home_team_id(loader, meta) is None:
            continue
        events = loader.load_full_match_events(meta)
        rows = [_shot_row(event, meta.match_id) for event in events if is_trainable_shot(event)]
        if rows:
            frames.append(pd.DataFrame(rows))
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def _pipeline(random_state: int) -> Pipeline:
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", "passthrough", list(FEATURE_NUMERIC)),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                list(FEATURE_CATEGORICAL),
            ),
        ]
    )
    return Pipeline(
        steps=[
            ("features", preprocessor),
            (
                "model",
                XGBClassifier(
                    n_estimators=200,
                    max_depth=4,
                    learning_rate=0.08,
                    subsample=0.9,
                    colsample_bytree=0.9,
                    scale_pos_weight=1,
                    n_jobs=1,
                    eval_metric="logloss",
                    verbosity=0,
                    random_state=random_state,
                ),
            ),
        ]
    )


def _feature_importances(model: Pipeline) -> dict[str, float]:
    estimator = model.named_steps["model"]
    names = list(model.named_steps["features"].get_feature_names_out())
    weights = np.asarray(estimator.feature_importances_, dtype=float)
    total = float(weights.sum()) or 1.0
    return {name: float(value / total) for name, value in zip(names, weights, strict=True)}


def _metrics(
    y_test: np.ndarray,
    proba: np.ndarray,
    *,
    importances: dict[str, float],
    n_train: int,
    n_test: int,
    coverage: CoverageSummary,
) -> XGModelMetricsDict:
    auc = float(roc_auc_score(y_test, proba)) if len(np.unique(y_test)) > 1 else 0.5
    return XGModelMetricsDict(
        auc_roc=auc,
        brier_score=float(brier_score_loss(y_test, proba)),
        feature_importances=importances,
        n_shots_train=n_train,
        n_shots_test=n_test,
        coverage=coverage,
    )


def _require_shots(frame: pd.DataFrame) -> None:
    if len(frame) < MIN_SHOTS:
        raise RuntimeError(
            f"Insufficient shot data for xG model fitting: found {len(frame)} shots, "
            f"minimum required is {MIN_SHOTS}"
        )


def fit_model(
    *,
    random_state: int = 42,
) -> tuple[Pipeline, XGModelMetricsDict]:
    """Fit the xG pipeline on located, non-own-goal shots with a resolved home side.

    The estimator is XGBoost. ``open_deg`` is the goal-mouth opening, not the
    bearing to the goal centre. Classes are not reweighted.
    """
    from lpf.analytics.data.loader import DataLoader

    loader = DataLoader.get_instance()
    frame = collect_shot_frame(loader)
    _require_shots(frame)
    coverage = loader.summarize_coverage()

    labels = frame["goal"].to_numpy(dtype=int)
    groups = frame["match_id"].to_numpy()
    train_idx, test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=random_state).split(
            frame, labels, groups
        )
    )
    model = _pipeline(random_state)
    columns = list(FEATURE_COLUMNS)
    model.fit(frame.iloc[train_idx][columns], labels[train_idx])
    proba = model.predict_proba(frame.iloc[test_idx][columns])[:, 1]
    metrics = _metrics(
        labels[test_idx],
        proba,
        importances=_feature_importances(model),
        n_train=len(train_idx),
        n_test=len(test_idx),
        coverage=coverage,
    )
    return model, metrics


class XGModelAnalyzer(BaseAnalyzer):
    """Expected-goals analyzer. Training is ``fit_xg_model``."""

    def run(self, events: list[CanonicalEvent], **kwargs: Any):  # type: ignore[override]
        """Training is ``fit_xg_model``, not ``run``."""
        del events, kwargs
        raise NotImplementedError("Use fit_xg_model() to train the xG model")
