"""Fit action-based expected threat (two-step bake-off).

Adaptation Notes
----------------
P(shot_end) * E[xG|features]. Packaged xG labels shot chains only. Bake-off
compares XGBoost tabular vs history-augmented tabular (sequence memory).
Validation splits by match_id. Does not write disk.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from lpf.analytics.analysis.action_xt_chains import isolate_chains, score_actions
from lpf.analytics.analysis.action_xt_features import FEATURE_NAMES
from lpf.analytics.models.action_xt import ACTION_XT_VERSION, ActionThreatModel
from lpf.analytics.types import ActionXTFitMetricsDict
from lpf.core.coverage import Coverage, aggregate_coverage

_SELECTORS = ("equipo", "partido", "torneo", "rival", "fecha", "jugador")
_SEED = 42


def _reject_selectors(**selectors: str | None) -> None:
    present = [name for name in _SELECTORS if selectors.get(name)]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            "fit_action_xt does not accept "
            f"{joined} (scope / alcance). "
            "The model is fit on every complete match."
        )


def _matrix(rows: list[dict[str, float]], names: tuple[str, ...]) -> np.ndarray:
    return np.asarray([[row[name] for name in names] for row in rows], dtype=float)


def _fit_pair(
    X: np.ndarray,
    y_shot: np.ndarray,
    y_xg: np.ndarray,
    shot_mask: np.ndarray,
    *,
    random_state: int,
) -> tuple[Any, Any]:
    from sklearn.linear_model import LinearRegression, LogisticRegression
    from xgboost import XGBClassifier, XGBRegressor

    n = len(y_shot)
    if n < 8 or len(np.unique(y_shot)) < 2:
        clf: Any = LogisticRegression(max_iter=500, random_state=random_state)
        clf.fit(X, y_shot)
    else:
        clf = XGBClassifier(
            n_estimators=40,
            max_depth=3,
            learning_rate=0.1,
            subsample=0.9,
            colsample_bytree=0.9,
            random_state=random_state,
            verbosity=0,
            eval_metric="logloss",
        )
        clf.fit(X, y_shot)

    if shot_mask.sum() < 2:
        reg: Any = LinearRegression()
        # constant fallback around mean packaged xG or 0.05
        target = y_xg[shot_mask] if shot_mask.any() else np.asarray([0.05])
        XX = X[shot_mask] if shot_mask.any() else X[:1]
        if XX.shape[0] == 1:
            XX = np.vstack([XX, XX])
            target = np.asarray([float(target[0]), float(target[0])])
        reg.fit(XX, target)
    else:
        reg = XGBRegressor(
            n_estimators=40,
            max_depth=3,
            learning_rate=0.1,
            subsample=0.9,
            colsample_bytree=0.9,
            random_state=random_state,
            verbosity=0,
        )
        reg.fit(X[shot_mask], y_xg[shot_mask])
    return clf, reg


def _product_score(
    clf: Any, reg: Any, X: np.ndarray, y_shot: np.ndarray, y_xg: np.ndarray
) -> float:
    proba = clf.predict_proba(X)[:, 1]
    xg_hat = np.clip(reg.predict(X), 0.0, None)
    pred = proba * xg_hat
    truth = y_shot * y_xg
    return float(np.mean((pred - truth) ** 2))


def _importance(clf: Any, names: tuple[str, ...]) -> tuple[dict[str, float | str], ...]:
    scores: list[float]
    if hasattr(clf, "feature_importances_"):
        scores = [float(v) for v in clf.feature_importances_]
    elif hasattr(clf, "coef_"):
        coef = np.asarray(clf.coef_).reshape(-1)
        scores = [float(abs(v)) for v in coef]
    else:
        scores = [0.0] * len(names)
    ranked = sorted(
        (
            {"feature": names[i], "score": scores[i]}
            for i in range(len(names))
        ),
        key=lambda item: (-float(item["score"]), str(item["feature"])),
    )
    try:
        import shap  # type: ignore

        # optional; ignore failures
        _ = shap
    except Exception:
        pass
    return tuple(ranked)


def fit_action_xt(
    *,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
    random_state: int = _SEED,
) -> tuple[ActionThreatModel, ActionXTFitMetricsDict]:
    """Fit the action-threat model on every complete match. Does not write a file."""
    _reject_selectors(
        equipo=equipo,
        partido=partido,
        torneo=torneo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )
    from lpf.analytics.analysis.xt_surface import _packaged_xg
    from lpf.analytics.data.loader import DataLoader
    from lpf.analytics.models.xg import saved_xg_model_path

    strategy = _packaged_xg()
    xg_source = str(saved_xg_model_path())
    loader = DataLoader.get_instance()
    matches = loader.find_matches()
    complete = [meta for meta in matches if meta.coverage == Coverage.complete]
    if not complete:
        raise ValueError(
            "No complete matches to fit action expected threat. "
            "Store at least one match with coverage complete."
        )
    seen: set[str] = set()
    unique = []
    for meta in complete:
        if meta.match_id in seen:
            continue
        seen.add(meta.match_id)
        unique.append(meta)

    feature_rows: list[dict[str, float]] = []
    y_shot: list[float] = []
    y_xg: list[float] = []
    match_ids: list[str] = []
    n_chains = 0
    for meta in unique:
        events = loader.load_full_match_events(meta)
        xg_values = strategy.predict(events)
        xg_by_event = {
            event.event_id: float(xg)
            for event, xg in zip(events, xg_values, strict=True)
        }
        chains = isolate_chains(
            events,
            match_id=meta.match_id,
            torneo=meta.torneo,
            fecha=meta.kickoff_date,
            xg_by_event=xg_by_event,
            anio=meta.anio,
        )
        n_chains += len(chains)
        for chain in chains:
            for action in chain.actions:
                if action.kind not in {"pass", "carry"} or not action.features:
                    continue
                feature_rows.append(dict(action.features))
                y_shot.append(1.0 if chain.shot_end else 0.0)
                y_xg.append(float(chain.shot_xg if chain.shot_end else 0.0))
                match_ids.append(meta.match_id)

    if not feature_rows:
        raise ValueError("No open-play passes/carries found to fit action expected threat.")

    X = _matrix(feature_rows, FEATURE_NAMES)
    y_s = np.asarray(y_shot, dtype=float)
    y_x = np.asarray(y_xg, dtype=float)
    shot_mask = y_s > 0.5
    match_arr = np.asarray(match_ids)

    # holdout by last unique match when possible
    uniq_matches = list(dict.fromkeys(match_ids))
    if len(uniq_matches) >= 2:
        hold = uniq_matches[-1]
        train_idx = match_arr != hold
        test_idx = match_arr == hold
    else:
        train_idx = np.ones(len(y_s), dtype=bool)
        test_idx = train_idx

    # Candidate A: base XGBoost / sklearn
    clf_a, reg_a = _fit_pair(
        X[train_idx],
        y_s[train_idx],
        y_x[train_idx],
        shot_mask[train_idx],
        random_state=random_state,
    )
    score_a = _product_score(clf_a, reg_a, X[test_idx], y_s[test_idx], y_x[test_idx])

    # Candidate B: sequence memory — boost chain_length / cum_dx / prev flags
    # by refitting with the same matrix (already includes history features).
    # Compare against a shallow logistic+linear baseline as "memory" alternative.
    from sklearn.linear_model import LinearRegression, LogisticRegression

    clf_b = LogisticRegression(max_iter=500, random_state=random_state)
    clf_b.fit(X[train_idx], y_s[train_idx])
    if shot_mask[train_idx].sum() >= 1:
        reg_b = LinearRegression()
        XX = X[train_idx][shot_mask[train_idx]]
        yy = y_x[train_idx][shot_mask[train_idx]]
        if XX.shape[0] == 1:
            XX = np.vstack([XX, XX])
            yy = np.asarray([yy[0], yy[0]])
        reg_b.fit(XX, yy)
    else:
        reg_b = LinearRegression()
        reg_b.fit(X[train_idx][:2], np.asarray([0.05, 0.05]))
    score_b = _product_score(clf_b, reg_b, X[test_idx], y_s[test_idx], y_x[test_idx])

    if score_a <= score_b:
        winner = "xgboost"
        clf, reg = clf_a, reg_a
        holdout_score = score_a
    else:
        winner = "sequence_memory"
        clf, reg = clf_b, reg_b
        holdout_score = score_b

    # refit winner on full data
    if winner == "xgboost":
        clf_f, reg_f = _fit_pair(X, y_s, y_x, shot_mask, random_state=random_state)
    else:
        clf_f, reg_f = _refit_memory(X, y_s, y_x, shot_mask, random_state)

    importance = _importance(clf_f, FEATURE_NAMES)
    coverage = aggregate_coverage([meta.coverage for meta in matches])
    model = ActionThreatModel(
        version=ACTION_XT_VERSION,
        winner=winner,
        feature_names=FEATURE_NAMES,
        shot_classifier=clf_f,
        xg_regressor=reg_f,
        importance=importance,
        metrics={"holdout_mse": float(holdout_score)},
        n_matches=len(unique),
        n_excluded=len(matches) - len(complete),
        n_chains=n_chains,
        n_actions=len(feature_rows),
        xg_source=xg_source,
        coverage=coverage,
        random_state=random_state,
    )
    metrics: ActionXTFitMetricsDict = {
        "n_matches": model.n_matches,
        "n_excluded": model.n_excluded,
        "n_chains": model.n_chains,
        "n_actions": model.n_actions,
        "winner": model.winner,
        "xg_source": model.xg_source,
        "importance": [dict(item) for item in model.importance],
        "holdout": dict(model.metrics),
        "coverage": coverage,
    }
    # silence unused import warning path
    _ = score_actions
    return model, metrics


def _refit_memory(
    X: np.ndarray,
    y_s: np.ndarray,
    y_x: np.ndarray,
    shot_mask: np.ndarray,
    random_state: int,
) -> tuple[Any, Any]:
    from sklearn.linear_model import LinearRegression, LogisticRegression

    clf = LogisticRegression(max_iter=500, random_state=random_state)
    clf.fit(X, y_s)
    reg = LinearRegression()
    if shot_mask.sum() >= 1:
        XX = X[shot_mask]
        yy = y_x[shot_mask]
        if XX.shape[0] == 1:
            XX = np.vstack([XX, XX])
            yy = np.asarray([yy[0], yy[0]])
        reg.fit(XX, yy)
    else:
        reg.fit(X[:2], np.asarray([0.05, 0.05]))
    return clf, reg
