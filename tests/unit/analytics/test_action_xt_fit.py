"""Unit tests for fit_action_xt."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import lpf.analytics as analytics

_FIXTURES = (
    Path(__file__).resolve().parents[2] / "fixtures" / "events" / "action-xt-torneo"
)


@pytest.fixture()
def action_xt_root(tmp_path: Path) -> Path:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "action-xt-torneo")
    analytics.configure(data_root=tmp_path)
    return tmp_path


def test_fit_rejects_selectors(action_xt_root: Path) -> None:
    with pytest.raises(ValueError, match="scope"):
        analytics.fit_action_xt(torneo="action-xt-torneo")


def test_fit_deterministic_and_importance(action_xt_root: Path) -> None:
    model_a, metrics_a = analytics.fit_action_xt(random_state=42)
    model_b, metrics_b = analytics.fit_action_xt(random_state=42)
    assert model_a.winner == model_b.winner
    assert metrics_a["n_matches"] >= 1
    assert metrics_a["n_actions"] >= 1
    assert metrics_a["importance"]
    assert model_a.n_matches == model_b.n_matches
    assert "xg_model.joblib" in metrics_a["xg_source"].replace("\\", "/")


def test_fit_does_not_write(action_xt_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    writes: list[str] = []

    def spy_write(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        writes.append(str(self))
        raise AssertionError("fit_action_xt must not write files")

    monkeypatch.setattr(Path, "write_text", spy_write)
    analytics.fit_action_xt(random_state=0)
    assert writes == []


def test_position_xt_still_exported() -> None:
    assert "fit_xt_surface" in analytics.__all__
    assert "fit_action_xt" in analytics.__all__
