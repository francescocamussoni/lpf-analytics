"""Regularized adjusted plus-minus (LPF recorte of Pantuso / Gelade–Hvattum).

Adaptation Notes
----------------
Reference: Gelade, G.A. and Hvattum, L.M. (2020), *On the relationship
between +/– ratings and event-level performance statistics*, Journal of
Sports Analytics 6:85–97, using Pantuso and Hvattum (2019) arXiv:1911.04689.

Identical to the paper: lineup segments, home goal-difference :math:`g(m,s)`,
:math:`11/|P|` normalisation, duration and scoreline weights, one
:math:`\\beta_p` per player identity, home advantage, 540-minute publication
threshold.

Omitted because the dataset cannot support them: age spline (no DOB),
multi-competition adjustment (one league), :math:`w_{TIME}` (short history),
similar-player shrinkage, extra red-card dummies (10 vs 11 already enters
via :math:`|P|`). Enhanced PM (saves + key passes) is out of product scope.

:math:`\\lambda` is not copied from Europe; it is chosen by 1-D Bayesian
optimisation with a temporal split and ``random_state``. Ridge is classical
Tikhonov toward 0, not the similar-player quadratic program.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from scipy.stats import norm
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel
from sklearn.linear_model import Ridge

from lpf.analytics.analysis.base import BaseAnalyzer
from lpf.analytics.analysis.lineup import MatchSegment, player_minutes, segment_match
from lpf.analytics.data.loader import DataLoader, MatchMeta, data_root_error
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.plus_minus import PlusMinusModel
from lpf.analytics.types import (
    PlusMinusFitMetricsDict,
    PlusMinusPlayerDict,
    PlusMinusRankingDict,
    PlusMinusRankingRowDict,
)
from lpf.core.coverage import Coverage, CoverageSummary

# Pantuso and Hvattum (2019) do not publish (ρ2, ρ3, ρ4) in Gelade–Hvattum 2020.
# Fallback: duration in minutes with a one-minute offset; scoreline junk at half.
RHO_2 = 1.0
RHO_3 = 1.0
RHO_4 = 0.5
LAMBDA_DOMAIN = (1e-4, 100.0)
LOG_LAMBDA_LO = -4.0
LOG_LAMBDA_HI = 2.0
DEFAULT_LAMBDA = 1.0
MIN_MATCHES_FOR_LAMBDA_SEARCH = 8
PUBLICABLE_MINUTES = 540.0
_BO_INIT = 4
_BO_STEPS = 8
_BO_CANDIDATES = 64
_SQUAD_YEARS = (2025, 2026, 2024)


def _load_player_squads(registry: Any) -> set[int]:
    """Load Opta squad JSONP files so ranking/query can resolve display names."""
    years: set[int] = set()
    for year in _SQUAD_YEARS:
        try:
            registry.load(year)
            years.add(year)
        except (FileNotFoundError, ValueError, OSError):
            continue
    return years


def segment_weight(duration_min: float, g0: int, g1: int) -> float:
    """Paper weights without :math:`w_{TIME}`: duration times scoreline junk."""
    w_duration = (duration_min + RHO_2) ** RHO_3
    w_goals = RHO_4 if abs(g0) >= 2 and abs(g1) >= 2 else 1.0
    return float(w_duration * w_goals)


def _player_ids(segments: list[MatchSegment]) -> list[str]:
    ids: set[str] = set()
    for segment in segments:
        ids.update(segment.home_player_ids)
        ids.update(segment.away_player_ids)
    return sorted(ids)


def design_matrix(
    segments: list[MatchSegment],
    player_ids: list[str],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rows = segments; columns = players then home-advantage."""
    index = {player_id: col for col, player_id in enumerate(player_ids)}
    n_rows = len(segments)
    n_cols = len(player_ids) + 1
    features = np.zeros((n_rows, n_cols), dtype=float)
    target = np.zeros(n_rows, dtype=float)
    weights = np.zeros(n_rows, dtype=float)
    for row, segment in enumerate(segments):
        n_home = len(segment.home_player_ids)
        n_away = len(segment.away_player_ids)
        if n_home:
            scale_home = 11.0 / n_home
            for player_id in segment.home_player_ids:
                features[row, index[player_id]] += scale_home
        if n_away:
            scale_away = 11.0 / n_away
            for player_id in segment.away_player_ids:
                features[row, index[player_id]] -= scale_away
        features[row, -1] = 1.0
        target[row] = float(segment.goal_diff)
        weights[row] = segment.weight
    return features, target, weights


def fit_ridge(
    features: np.ndarray,
    target: np.ndarray,
    weights: np.ndarray,
    lambda_: float,
) -> np.ndarray:
    estimator = Ridge(alpha=float(lambda_), fit_intercept=False)
    estimator.fit(features, target, sample_weight=weights)
    return np.asarray(estimator.coef_, dtype=float)


def _weighted_mse(
    coef: np.ndarray,
    features: np.ndarray,
    target: np.ndarray,
    weights: np.ndarray,
) -> float:
    residual = features @ coef - target
    return float(np.average(residual**2, weights=weights))


def _temporal_split(
    segments: list[MatchSegment],
) -> tuple[list[MatchSegment], list[MatchSegment]] | None:
    by_match: dict[str, str] = {}
    for segment in segments:
        by_match.setdefault(segment.match_id, segment.kickoff_date)
    ordered = sorted(by_match.items(), key=lambda item: (item[1], item[0]))
    n_matches = len(ordered)
    if n_matches < MIN_MATCHES_FOR_LAMBDA_SEARCH:
        return None
    cut = max(1, int(n_matches * 0.7))
    if cut >= n_matches:
        cut = n_matches - 1
    train_ids = {match_id for match_id, _ in ordered[:cut]}
    val_ids = {match_id for match_id, _ in ordered[cut:]}
    train = [segment for segment in segments if segment.match_id in train_ids]
    val = [segment for segment in segments if segment.match_id in val_ids]
    if not train or not val:
        return None
    return train, val


def _expected_improvement(mu: np.ndarray, sigma: np.ndarray, best: float, xi: float = 0.01) -> np.ndarray:
    sigma = np.maximum(sigma, 1e-12)
    z = (best - mu - xi) / sigma
    return (best - mu - xi) * norm.cdf(z) + sigma * norm.pdf(z)


def search_lambda(
    segments: list[MatchSegment],
    player_ids: list[str],
    random_state: int,
) -> tuple[float, str, float | None]:
    """1-D Bayesian search on log10 λ. Skips when too few matches."""
    split = _temporal_split(segments)
    if split is None:
        return DEFAULT_LAMBDA, "skipped_small_sample", None
    train, val = split

    def evaluate(log_lambda: float) -> float:
        lambda_ = float(10.0**log_lambda)
        features_tr, target_tr, weights_tr = design_matrix(train, player_ids)
        coef = fit_ridge(features_tr, target_tr, weights_tr, lambda_)
        features_va, target_va, weights_va = design_matrix(val, player_ids)
        return _weighted_mse(coef, features_va, target_va, weights_va)

    log_obs = list(np.linspace(LOG_LAMBDA_LO, LOG_LAMBDA_HI, _BO_INIT))
    scores = [evaluate(value) for value in log_obs]
    kernel = ConstantKernel(1.0, constant_value_bounds="fixed") * Matern(
        nu=2.5
    ) + WhiteKernel(noise_level=1e-4, noise_level_bounds="fixed")
    gp = GaussianProcessRegressor(
        kernel=kernel,
        random_state=random_state,
        normalize_y=True,
        n_restarts_optimizer=0,
    )
    candidates = np.linspace(LOG_LAMBDA_LO, LOG_LAMBDA_HI, _BO_CANDIDATES)
    for _ in range(_BO_STEPS):
        gp.fit(np.asarray(log_obs).reshape(-1, 1), np.asarray(scores))
        mu, sigma = gp.predict(candidates.reshape(-1, 1), return_std=True)
        ei = _expected_improvement(mu, sigma, min(scores))
        taken = {round(value, 8) for value in log_obs}
        for index, candidate in enumerate(candidates):
            if round(float(candidate), 8) in taken:
                ei[index] = -np.inf
        nxt = float(candidates[int(np.argmax(ei))])
        log_obs.append(nxt)
        scores.append(evaluate(nxt))
    best_i = int(np.argmin(scores))
    return float(10.0 ** log_obs[best_i]), "bayesian", float(scores[best_i])


def _home_away_ids(loader: DataLoader, meta: MatchMeta) -> tuple[str, str] | None:
    payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
    home_slug = slugify_team_name(str(payload.get("home_team") or ""))
    away_slug = slugify_team_name(str(payload.get("away_team") or ""))
    if not home_slug or not away_slug:
        return None
    try:
        return (
            loader.team_id_for_match(meta, home_slug),
            loader.team_id_for_match(meta, away_slug),
        )
    except ValueError:
        return None


class PlusMinusAnalyzer(BaseAnalyzer):
    """Ridge plus-minus fitted with ``fit()`` (same pattern as xG)."""

    def run(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        """Training is exposed via ``fit()`` rather than ``run()``."""
        raise NotImplementedError("Use fit() to train the plus-minus model")

    def collect_segments(
        self,
        metas: list[MatchMeta],
    ) -> tuple[list[MatchSegment], int]:
        """Return segments from complete matches with a starting XI, plus skip count."""
        loader = DataLoader.get_instance()
        segments: list[MatchSegment] = []
        n_excluded = 0
        seen: set[str] = set()
        for meta in metas:
            if meta.match_id in seen:
                continue
            seen.add(meta.match_id)
            if meta.coverage != Coverage.complete:
                n_excluded += 1
                continue
            sides = _home_away_ids(loader, meta)
            if sides is None:
                continue
            home_id, away_id = sides
            events = loader.load_full_match_events(meta)
            match_segments = segment_match(
                events,
                match_id=meta.match_id,
                kickoff_date=meta.kickoff_date,
                home_team_id=home_id,
                away_team_id=away_id,
            )
            segments.extend(match_segments)
        return segments, n_excluded

    def fit(
        self,
        *,
        torneo: str | None = None,
        coverage: CoverageSummary,
        random_state: int = 42,
    ) -> tuple[PlusMinusModel, PlusMinusFitMetricsDict]:
        """Estimate :math:`\\beta_p` and :math:`\\beta^H` on the resolved scope."""
        loader = DataLoader.get_instance()
        if torneo:
            loader.require_torneo(torneo)
        metas = loader.find_matches(season_slug=torneo)
        if not metas and torneo:
            raise data_root_error(f"No events for torneo '{torneo}'")
        segments, n_excluded = self.collect_segments(metas)
        if not segments:
            raise RuntimeError(
                "No plus-minus segments: need complete matches with a starting XI"
            )
        player_ids = _player_ids(segments)
        if not player_ids:
            raise RuntimeError("No plus-minus segments: need complete matches with a starting XI")
        lambda_, search_mode, val_mse = search_lambda(segments, player_ids, random_state)
        features, target, weights = design_matrix(segments, player_ids)
        coef = fit_ridge(features, target, weights, lambda_)
        ratings = {
            player_id: float(coef[index]) for index, player_id in enumerate(player_ids)
        }
        home_advantage = float(coef[-1])
        minutes = player_minutes(segments)
        n_matches = len({segment.match_id for segment in segments})
        scope = torneo if torneo else "corpus"
        model = PlusMinusModel(
            scope=scope,
            lambda_=lambda_,
            lambda_search=search_mode,
            lambda_domain=LAMBDA_DOMAIN,
            home_advantage=home_advantage,
            ratings=ratings,
            minutes=minutes,
            random_state=random_state,
            coverage=coverage,
            n_matches=n_matches,
            n_segments=len(segments),
            n_players=len(player_ids),
        )
        metrics: PlusMinusFitMetricsDict = {
            "n_matches": n_matches,
            "n_segments": len(segments),
            "n_players": len(player_ids),
            "n_excluded_incomplete": n_excluded,
            "lambda_": lambda_,
            "lambda_search": search_mode,
            "lambda_domain": LAMBDA_DOMAIN,
            "val_mse": val_mse,
            "home_advantage": home_advantage,
            "coverage": coverage,
        }
        return model, metrics

    def query_player(
        self,
        jugador: str,
        model: PlusMinusModel,
    ) -> PlusMinusPlayerDict:
        from lpf.analytics.data.player_registry import PlayerRegistry

        if not isinstance(model, PlusMinusModel):
            raise TypeError("model must be a PlusMinusModel from fit_plus_minus")
        registry = PlayerRegistry.get_instance()
        years = _load_player_squads(registry)
        scope_ids = set(model.ratings)
        dummy_events = [
            CanonicalEvent(
                event_id="pm-scope",
                seq=0,
                period=1,
                minute=0,
                second=0,
                type_name="pass",
                raw_type_id=1,
                outcome=None,
                team_id="scope",
                player_id=player_id,
                x=0.0,
                y=0.0,
                end_x=None,
                end_y=None,
                body_part=None,
                fast_break=False,
                on_target=None,
                head_pass=False,
                from_set_piece=False,
            )
            for player_id in scope_ids
        ]
        jugador_id, jugador_name = registry.resolve_jugador(
            jugador, dummy_events, years=years or None
        )
        if jugador_id not in model.ratings:
            raise ValueError(
                f"Jugador '{jugador}' is not in this plus-minus model "
                f"(scope {model.scope!r})"
            )
        minutes = float(model.minutes.get(jugador_id, 0.0))
        return {
            "jugador_id": jugador_id,
            "jugador_name": jugador_name,
            "rating": float(model.ratings[jugador_id]),
            "minutes": minutes,
            "publicable": minutes >= PUBLICABLE_MINUTES,
            "scope": model.scope,
            "lambda_": model.lambda_,
            "coverage": model.coverage,
        }

    def ranking(self, model: PlusMinusModel) -> PlusMinusRankingDict:
        if not isinstance(model, PlusMinusModel):
            raise TypeError("model must be a PlusMinusModel from fit_plus_minus")
        from lpf.analytics.data.player_registry import PlayerRegistry

        registry = PlayerRegistry.get_instance()
        _load_player_squads(registry)
        rows: list[PlusMinusRankingRowDict] = []
        for player_id, minutes in model.minutes.items():
            if minutes < PUBLICABLE_MINUTES:
                continue
            rows.append(
                {
                    "jugador_id": player_id,
                    "jugador_name": registry.get_name(player_id),
                    "rating": float(model.ratings[player_id]),
                    "minutes": float(minutes),
                }
            )
        rows.sort(key=lambda row: (-row["rating"], -row["minutes"], row["jugador_id"]))
        return {
            "scope": model.scope,
            "n_publicable": len(rows),
            "rows": rows,
            "coverage": model.coverage,
        }
