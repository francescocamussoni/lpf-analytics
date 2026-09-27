"""Player contribution from a frozen expected-threat chain."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.models.xt import format_published

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


def _configure(tmp_path: Path) -> None:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    PlayerRegistry.get_instance()._cache.clear()


def _add_match_without_passer(tmp_path: Path) -> None:
    source = (
        tmp_path
        / "events"
        / "xt-torneo"
        / "home-fc"
        / "away-fc"
        / "2026-05-01"
        / "xt_match_001.events.json"
    )
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["source_match_id"] = "xt_match_003"
    payload["kickoff_date"] = "2026-05-15"
    for event in payload["events"]:
        if event["event_id"] == "setup-h":
            for qualifier in event["qualifiers"]:
                if qualifier["qualifierId"] == 30:
                    qualifier["value"] = qualifier["value"].replace("xt-h01", "xt-h12")
        if event["event_id"] == "pass-ok":
            event["player_id"] = "xt-h12"
    dest = (
        tmp_path
        / "events"
        / "xt-torneo"
        / "home-fc"
        / "away-fc"
        / "2026-05-15"
        / "xt_match_003.events.json"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload), encoding="utf-8")
    DataLoader.get_instance().clear_cache()


def test_one_match_is_the_sum_and_chain_stays_frozen(tmp_path: Path) -> None:
    _configure(tmp_path)
    chain, _metrics = lpf.analytics.fit_xt_chain()
    before = chain.xt
    row = lpf.analytics.analyze_xt_player(
        chain,
        "home-fc",
        "xt-h01",
        torneo="xt-torneo",
        partido="xt_match_001",
    )
    assert row["matches"] == 1
    assert row["total_published"] == format_published(row["total"])
    assert row["average_published"] == row["total_published"]
    assert chain.xt == before


def test_tournament_divides_only_by_matches_on_pitch(tmp_path: Path) -> None:
    _configure(tmp_path)
    _add_match_without_passer(tmp_path)
    chain, metrics = lpf.analytics.fit_xt_chain()
    assert metrics["n_matches"] == 2
    row = lpf.analytics.analyze_xt_player(
        chain, "home-fc", "xt-h01", torneo="xt-torneo"
    )
    assert row["matches"] == 1
    one = lpf.analytics.analyze_xt_player(
        chain,
        "home-fc",
        "xt-h01",
        torneo="xt-torneo",
        partido="xt_match_001",
    )
    assert row["total"] == pytest.approx(one["total"])
    assert row["average"] == pytest.approx(one["total"])


def test_on_pitch_without_valued_actions_is_zero(tmp_path: Path) -> None:
    _configure(tmp_path)
    chain, _metrics = lpf.analytics.fit_xt_chain()
    row = lpf.analytics.analyze_xt_player(
        chain, "home-fc", "xt-h03", torneo="xt-torneo", partido="xt_match_001"
    )
    assert row["matches"] == 1
    assert row["total"] == 0.0
    assert row["total_published"] == "0.000"


def test_absent_player_is_an_error(tmp_path: Path) -> None:
    _configure(tmp_path)
    chain, _metrics = lpf.analytics.fit_xt_chain()
    with pytest.raises(ValueError, match="campo"):
        lpf.analytics.analyze_xt_player(
            chain, "home-fc", "xt-h12", torneo="xt-torneo", partido="xt_match_001"
        )


def test_ambiguous_name_lists_candidates(tmp_path: Path) -> None:
    _configure(tmp_path)
    players = tmp_path / "players"
    players.mkdir()
    body = {
        "squad": [
            {
                "contestantId": "t-home",
                "person": [
                    {"id": "xt-h01", "matchName": "A. Perez", "lastName": "Perez"},
                    {"id": "xt-h02", "matchName": "B. Perez", "lastName": "Perez"},
                ],
            }
        ]
    }
    (players / "players_2026.json").write_text(
        "Wff(" + json.dumps(body) + ")",
        encoding="utf-8",
    )
    chain, _metrics = lpf.analytics.fit_xt_chain()
    with pytest.raises(ValueError, match="Ambiguous"):
        lpf.analytics.analyze_xt_player(
            chain, "home-fc", "Perez", torneo="xt-torneo", partido="xt_match_001"
        )


def test_passed_source_requires_the_estimator_again(tmp_path: Path) -> None:
    _configure(tmp_path)

    class _Estimator:
        def predict_proba(self, frame: object) -> object:
            import numpy as np

            size = len(frame)  # type: ignore[arg-type]
            return np.column_stack([np.zeros(size), np.full(size, 0.2)])

    chain, metrics = lpf.analytics.fit_xt_chain(xg_model=_Estimator())
    assert metrics["xg_source"] == "passed"
    with pytest.raises(ValueError, match="passed"):
        lpf.analytics.analyze_xt_player(
            chain, "home-fc", "xt-h01", torneo="xt-torneo", partido="xt_match_001"
        )


def test_saved_fingerprint_mismatch_is_an_error(tmp_path: Path) -> None:
    _configure(tmp_path)
    chain, _metrics = lpf.analytics.fit_xt_chain()
    broken = replace(chain, xg_fingerprint="0" * 64)
    with pytest.raises(RuntimeError, match="fingerprint"):
        lpf.analytics.analyze_xt_player(
            broken, "home-fc", "xt-h01", torneo="xt-torneo", partido="xt_match_001"
        )
