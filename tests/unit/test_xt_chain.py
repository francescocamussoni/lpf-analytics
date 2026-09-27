"""Fit tests for the 192-zone expected-threat chain."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.analysis.factory import AnalyzerFactory
from lpf.analytics.analysis.xt_chain import chain_from_matches, solve_chain
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.core.coverage import Coverage, aggregate_coverage

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


def _configure(tmp_path: Path) -> None:
    dest = tmp_path / "events" / "xt-torneo"
    shutil.copytree(_FIXTURES, dest)
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()


def _event(**overrides: object) -> CanonicalEvent:
    payload: dict[str, object] = {
        "event_id": "e",
        "seq": 0,
        "period": 1,
        "minute": 1,
        "second": 0,
        "type_name": "pass",
        "raw_type_id": 1,
        "outcome": "success",
        "team_id": "t-home",
        "player_id": "xt-h01",
        "x": 10.0,
        "y": 10.0,
        "end_x": 20.0,
        "end_y": 10.0,
        "body_part": None,
        "fast_break": False,
        "on_target": None,
        "head_pass": False,
        "from_set_piece": False,
        "located": True,
        "shot_situation": None,
        "own_goal": False,
    }
    payload.update(overrides)
    return CanonicalEvent(**payload)  # type: ignore[arg-type]


class _ConstantXG:
    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        return [0.4 for _event in events]


def test_factory_creates_xt_analyzer() -> None:
    analyzer = AnalyzerFactory.create("xt")
    assert analyzer.__class__.__name__ == "XTChainAnalyzer"


def test_fit_fixture_dedupes_and_filters_events(tmp_path: Path) -> None:
    _configure(tmp_path)
    chain_a, metrics = lpf.analytics.fit_xt_chain()
    chain_b, _again = lpf.analytics.fit_xt_chain()
    assert metrics["n_matches"] == 1
    assert metrics["n_excluded"] == 1
    assert metrics["n_passes"] == 1
    assert metrics["n_shots"] == 1
    assert metrics["n_losses"] == 1
    assert metrics["bins_x"] == 16
    assert metrics["bins_y"] == 12
    assert metrics["xg_source"] == "saved"
    assert chain_a.xt == chain_b.xt
    assert any(count == 0 for count in chain_a.n_actions)
    assert all(value == 0.0 for value, count in zip(chain_a.xt, chain_a.n_actions, strict=True) if count == 0)


def test_fit_rejects_club_selector() -> None:
    with pytest.raises(ValueError, match="scope"):
        lpf.analytics.fit_xt_chain(equipo="boca-juniors")


def test_passed_model_wins_over_packaged_file(tmp_path: Path) -> None:
    _configure(tmp_path)

    class _Estimator:
        def predict_proba(self, frame: object) -> object:
            import numpy as np

            size = len(frame)  # type: ignore[arg-type]
            return np.column_stack([np.zeros(size), np.full(size, 0.4)])

    _chain, metrics = lpf.analytics.fit_xt_chain(xg_model=_Estimator())
    assert metrics["xg_source"] == "passed"


def test_missing_joblib_uses_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _configure(tmp_path)
    monkeypatch.setattr(
        "lpf.analytics.models.xg.saved_xg_model_path",
        lambda: tmp_path / "missing.joblib",
    )
    _chain, metrics = lpf.analytics.fit_xt_chain()
    assert metrics["xg_source"] == "fallback"


def test_unreadable_joblib_does_not_fall_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure(tmp_path)
    bad = tmp_path / "broken.joblib"
    bad.write_bytes(b"not-a-joblib")
    monkeypatch.setattr("lpf.analytics.models.xg.saved_xg_model_path", lambda: bad)
    with pytest.raises(RuntimeError, match="respaldo"):
        lpf.analytics.fit_xt_chain()


def test_g_is_shot_xg_over_actions_and_a_goal_does_not_add_one() -> None:
    shot = _event(
        event_id="shot",
        type_name="shot",
        outcome="goal",
        x=10.0,
        y=10.0,
        end_x=None,
        end_y=None,
        shot_situation="open_play",
        raw_type_id=16,
    )
    losses = [
        _event(
            event_id=f"loss-{index}",
            seq=index,
            type_name="pass",
            outcome="fail",
            x=10.0,
            y=10.0,
            end_x=None,
            end_y=None,
            player_id="xt-h02",
        )
        for index in range(9)
    ]
    chain, metrics = chain_from_matches(
        [("m", [shot, *losses])],
        strategy=_ConstantXG(),
        xg_source="passed",
        xg_fingerprint="",
        n_excluded=0,
        coverage=aggregate_coverage([Coverage.complete]),
    )
    from lpf.analytics.models.xt import bin_index

    zone = bin_index(10.0, 10.0)
    assert metrics["n_shots"] == 1
    assert chain.g[zone] == pytest.approx(0.4 / 10)
    assert chain.n_actions[zone] == 10


def test_pass_only_row_is_pinned_to_zero() -> None:
    xt, _g, _transition, n_actions = solve_chain(
        moves=[(0, 1), (1, 0)],
        shots=[],
        losses=[],
    )
    assert n_actions[0] == 1
    assert n_actions[1] == 1
    assert xt[0] == 0.0
    assert xt[1] == 0.0


def test_no_complete_matches_raise(tmp_path: Path) -> None:
    partial = _FIXTURES / "home-fc" / "away-fc" / "2026-05-08"
    dest = tmp_path / "events" / "xt-torneo" / "home-fc" / "away-fc" / "2026-05-08"
    shutil.copytree(partial, dest)
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    with pytest.raises(RuntimeError, match="complete"):
        lpf.analytics.fit_xt_chain()
