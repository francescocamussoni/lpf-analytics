"""Unit tests for ``fit_plus_minus`` (T009 — written to fail before T010–T013)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import lpf.analytics
from event_layout import configure_matches, home_files
from lpf.analytics.data.loader import DataLoader

_PM_COMPLETE = home_files("pm_match_002")[0]


def _copy_pm_corpus(tmp_path: Path) -> Path:
    return configure_matches(tmp_path, "pm_match_001", "pm_match_002", "pm_match_003")


def _configure(tmp_path: Path) -> None:
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()


def test_fit_counts_complete_matches_and_excludes_partial(tmp_path: Path):
    root = _copy_pm_corpus(tmp_path)
    _configure(root)
    model, metrics = lpf.analytics.fit_plus_minus(random_state=42)
    assert metrics["n_matches"] == 2
    assert metrics["n_excluded_incomplete"] == 1
    assert metrics["n_segments"] > 0
    assert metrics["n_players"] > 0
    assert metrics["lambda_search"] == "paper_default"
    assert metrics["lambda_"] == pytest.approx(16.0)
    assert metrics["paper_lambda_loss"] is None
    assert model.n_matches == 2
    assert "pm-h09" in model.ratings
    assert "pm-h12" in model.ratings


def test_fit_is_deterministic(tmp_path: Path):
    root = _copy_pm_corpus(tmp_path)
    _configure(root)
    model_a, _ = lpf.analytics.fit_plus_minus(random_state=42)
    DataLoader.get_instance().clear_cache()
    model_b, _ = lpf.analytics.fit_plus_minus(random_state=42)
    assert model_a.ratings == model_b.ratings
    assert model_a.lambda_ == model_b.lambda_
    assert model_a.home_advantage == model_b.home_advantage


def test_fit_does_not_filter_by_year(tmp_path: Path):
    """Plus-minus reads every canonical match. A second year stays in the fit."""
    root = _copy_pm_corpus(tmp_path)
    other = (
        root
        / "events"
        / "2025"
        / "clausura"
        / "home-fc"
        / "away-fc"
        / "fecha-01"
    )
    other.mkdir(parents=True)
    source = Path(__file__).resolve().parents[1] / "fixtures" / "events" / _PM_COMPLETE
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["source_match_id"] = "pm_other_001"
    payload["anio"] = "2025"
    payload["torneo"] = "clausura"
    payload["jornada"] = "fecha-01"
    payload["kickoff_date"] = "2025-05-01"
    for event in payload["events"]:
        if event.get("type_id") == 34 and event.get("team_id") == "team-pm-home":
            event["qualifiers"][0]["value"] = ",".join(
                [f"other-h{i:02d}" for i in range(1, 12)]
            )
    (other / "pm_other_001.events.json").write_text(json.dumps(payload), encoding="utf-8")
    _configure(root)
    model, _ = lpf.analytics.fit_plus_minus(random_state=42)
    assert "other-h01" in model.ratings
    assert "pm-h01" in model.ratings


def test_unknown_torneo_raises_file_not_found(tmp_path: Path):
    root = _copy_pm_corpus(tmp_path)
    _configure(root)
    with pytest.raises(FileNotFoundError):
        lpf.analytics.fit_plus_minus(torneo="does-not-exist", random_state=42)


def test_zero_complete_with_xi_raises_runtime_error(tmp_path: Path):
    root = configure_matches(tmp_path, "pm_match_003")
    _configure(root)
    with pytest.raises(RuntimeError, match="segment"):
        lpf.analytics.fit_plus_minus(random_state=42)


def test_fit_does_not_write_files(tmp_path: Path):
    root = _copy_pm_corpus(tmp_path)
    _configure(root)
    before = {path: path.stat().st_mtime_ns for path in tmp_path.rglob("*") if path.is_file()}
    lpf.analytics.fit_plus_minus(random_state=42)
    after = {path: path.stat().st_mtime_ns for path in tmp_path.rglob("*") if path.is_file()}
    assert after == before
