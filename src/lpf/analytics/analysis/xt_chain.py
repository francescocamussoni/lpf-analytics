"""Count open-play moves, shots and losses, then solve the threat chain.

Adaptation Notes
----------------
Sixteen by twelve cells in the attacking frame. No pressure split, no
carries, no clearance treated as a pass, no realized 0/1 goals, and no
per-match refit. ``g_i`` is the sum of each real shot's xG divided by
``N_i``, not the xG of the cell centre. A row that is only completed
passes is pinned to ``xt = 0`` before ``numpy.linalg.solve`` so a closed
class does not make the system singular. See ``docs/expected_threat.md``.
"""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np

from lpf.analytics.analysis.base import BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import BINS_X, BINS_Y, N_ZONES, ThreatChain, bin_index
from lpf.analytics.types import XTFitMetricsDict
from lpf.core.coverage import Coverage, CoverageSummary, aggregate_coverage

_LOSS_TYPES = frozenset(
    {
        "offside_pass",
        "out",
        "turnover",
        "dispossessed",
        "error",
        "shield_ball_out",
        "caught_offside",
    }
)
_SHOT_SITUATIONS = frozenset({"open_play", "fast_break"})


def classify_event(event: CanonicalEvent) -> str:
    """Return ``move``, ``shot``, ``loss`` or ``ignore`` from canonical fields."""
    if not event.located:
        return "ignore"
    if event.type_name == "pass":
        if event.from_set_piece:
            return "ignore"
        completed = event.outcome in {None, "success"}
        has_end = event.end_x is not None and event.end_y is not None
        if completed and has_end:
            return "move"
        if event.outcome == "fail":
            return "loss"
        return "ignore"
    if event.type_name == "shot":
        if event.own_goal:
            return "ignore"
        if event.shot_situation in _SHOT_SITUATIONS:
            return "shot"
        return "ignore"
    if event.type_name == "take_on":
        if event.outcome == "fail":
            return "loss"
        return "ignore"
    if event.type_name in _LOSS_TYPES:
        return "loss"
    return "ignore"


def solve_chain(
    moves: list[tuple[int, int]],
    shots: list[tuple[int, float]],
    losses: list[int],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return ``xt``, ``g``, ``A`` and ``n_actions`` for one pooled count.

    A zone with no actions stays at 0. A zone whose actions are only
    completed passes is pinned to 0 so ``I - A`` is not singular.
    """
    move_count = np.zeros((N_ZONES, N_ZONES), dtype=float)
    shot_count = np.zeros(N_ZONES, dtype=float)
    xg_sum = np.zeros(N_ZONES, dtype=float)
    loss_count = np.zeros(N_ZONES, dtype=float)
    for origin, dest in moves:
        move_count[origin, dest] += 1.0
    for origin, xg in shots:
        shot_count[origin] += 1.0
        xg_sum[origin] += float(xg)
    for origin in losses:
        loss_count[origin] += 1.0

    n_actions = move_count.sum(axis=1) + shot_count + loss_count
    transition = np.zeros((N_ZONES, N_ZONES), dtype=float)
    threat = np.zeros(N_ZONES, dtype=float)
    active = n_actions > 0
    transition[active] = move_count[active] / n_actions[active, None]
    threat[active] = xg_sum[active] / n_actions[active]

    system = np.eye(N_ZONES) - transition
    rhs = threat.copy()
    pass_only = np.flatnonzero(active & (shot_count == 0) & (loss_count == 0))
    for index in pass_only:
        system[index, :] = 0.0
        system[index, index] = 1.0
        rhs[index] = 0.0

    xt = np.linalg.solve(system, rhs)
    xt[np.abs(xt) < 1e-12] = 0.0
    return xt, threat, transition, n_actions


def _predict_shots(strategy: Any, shots: list[CanonicalEvent]) -> list[float]:
    if not shots:
        return []
    values = strategy.predict(shots)
    if len(values) != len(shots):
        raise RuntimeError("xG strategy returned a value count that does not match the shots")
    return [float(value) for value in values]


def chain_from_matches(
    matches: list[tuple[str, list[CanonicalEvent]]],
    *,
    strategy: Any,
    xg_source: str,
    xg_fingerprint: str,
    n_excluded: int,
    coverage: CoverageSummary,
) -> tuple[ThreatChain, XTFitMetricsDict]:
    """Pool classified actions and solve once. Does not write files."""
    moves: list[tuple[int, int]] = []
    shot_events: list[CanonicalEvent] = []
    shot_bins: list[int] = []
    losses: list[int] = []
    n_passes = 0
    n_losses = 0

    for _match_id, events in matches:
        for event in events:
            kind = classify_event(event)
            if kind == "move":
                assert event.end_x is not None and event.end_y is not None
                moves.append((bin_index(event.x, event.y), bin_index(event.end_x, event.end_y)))
                n_passes += 1
            elif kind == "shot":
                shot_events.append(event)
                shot_bins.append(bin_index(event.x, event.y))
            elif kind == "loss":
                losses.append(bin_index(event.x, event.y))
                n_losses += 1

    xg_values = _predict_shots(strategy, shot_events)
    shots = list(zip(shot_bins, xg_values, strict=True))
    xt, threat, transition, n_actions = solve_chain(moves, shots, losses)
    match_ids = tuple(sorted({match_id for match_id, _events in matches}))
    chain = ThreatChain(
        xt=tuple(float(value) for value in xt),
        g=tuple(float(value) for value in threat),
        n_actions=tuple(int(value) for value in n_actions),
        A=tuple(tuple(float(value) for value in row) for row in transition),
        xg_source=xg_source,
        xg_fingerprint=xg_fingerprint,
        n_matches=len(match_ids),
        match_ids=match_ids,
        n_excluded=n_excluded,
        coverage=coverage,
    )
    metrics: XTFitMetricsDict = {
        "n_matches": chain.n_matches,
        "n_excluded": n_excluded,
        "n_passes": n_passes,
        "n_shots": len(shots),
        "n_losses": n_losses,
        "xg_source": xg_source,
        "bins_x": BINS_X,
        "bins_y": BINS_Y,
        "coverage": coverage,
    }
    return chain, metrics


def resolve_xg(xg_model: Any | None) -> tuple[Any, str, str]:
    """Return ``(strategy, source, fingerprint)`` in the locked source order.

    A passed estimator wins. Otherwise the packaged joblib is loaded.
    A missing file uses the logistic fallback. An unreadable file raises
    ``RuntimeError`` and does not fall back.
    """
    from lpf.analytics.models.xg import (
        FallbackXGStrategy,
        ModelXGStrategy,
        saved_xg_model_path,
    )

    if xg_model is not None:
        return ModelXGStrategy(xg_model), "passed", ""

    path = saved_xg_model_path()
    if not path.is_file():
        return FallbackXGStrategy(), "fallback", ""

    try:
        import joblib

        model = joblib.load(path)
    except Exception as exc:
        raise RuntimeError(
            f"No se pudo leer el modelo de xG en {path}. "
            "No se usa el respaldo cuando el archivo existe y no se puede abrir."
        ) from exc
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    return ModelXGStrategy(model), "saved", fingerprint


def strategy_for_chain(chain: ThreatChain, xg_model: Any | None) -> Any:
    """Reopen the xG source recorded on ``chain``. Does not refit zone values."""
    from lpf.analytics.models.xg import (
        FallbackXGStrategy,
        ModelXGStrategy,
        saved_xg_model_path,
    )

    if chain.xg_source == "passed":
        if xg_model is None:
            raise ValueError(
                "xg_source is 'passed'; provide xg_model again "
                "(scope). The packaged file and the fallback are not substitutes."
            )
        return ModelXGStrategy(xg_model)
    if chain.xg_source == "fallback":
        return FallbackXGStrategy()
    if chain.xg_source != "saved":
        raise ValueError(f"unknown xg_source {chain.xg_source!r}")

    path = saved_xg_model_path()
    if not path.is_file():
        raise RuntimeError(f"El modelo de xG guardado no está en {path}")
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    if fingerprint != chain.xg_fingerprint:
        raise RuntimeError(
            "El SHA-256 del modelo de xG no coincide con xg_fingerprint de la cadena. "
            "No se sustituye la fuente."
        )
    try:
        import joblib

        model = joblib.load(path)
    except Exception as exc:
        raise RuntimeError(f"No se pudo leer el modelo de xG en {path}") from exc
    return ModelXGStrategy(model)


class XTChainAnalyzer(BaseAnalyzer):
    """Fit the league chain. ``run`` is unused; call ``fit``."""

    def run(self, *args: Any, **kwargs: Any) -> None:
        raise NotImplementedError("Use fit() to build the expected-threat chain")

    def fit(self, *, xg_model: Any | None = None) -> tuple[ThreatChain, XTFitMetricsDict]:
        """Fit on every complete match. Each match id enters once."""
        from lpf.analytics.data.loader import DataLoader, data_root_error

        loader = DataLoader.get_instance()
        metas = loader.find_matches()
        if not metas:
            raise data_root_error("No event data to fit the expected-threat chain")

        included: list[tuple[str, list[CanonicalEvent]]] = []
        excluded_coverages: list[Coverage] = []
        included_coverages: list[Coverage] = []
        for meta in metas:
            if meta.coverage != Coverage.complete:
                excluded_coverages.append(meta.coverage)
                continue
            events = loader.load_full_match_events(meta)
            included.append((meta.match_id, events))
            included_coverages.append(meta.coverage)

        if not included:
            raise RuntimeError(
                "No complete matches to fit the expected-threat chain. "
                "Incomplete coverage is excluded and is not replaced by a zero chain."
            )

        strategy, source, fingerprint = resolve_xg(xg_model)
        return chain_from_matches(
            included,
            strategy=strategy,
            xg_source=source,
            xg_fingerprint=fingerprint,
            n_excluded=len(excluded_coverages),
            coverage=aggregate_coverage(included_coverages),
        )
