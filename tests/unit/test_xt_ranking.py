"""Team ranking order uses the unrounded total."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.models.xt import N_ZONES, ThreatChain, format_published
from lpf.core.coverage import CoverageSummary

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


def _zero_chain() -> ThreatChain:
    zeros = tuple(0.0 for _ in range(N_ZONES))
    eye = tuple(tuple(1.0 if i == j else 0.0 for j in range(N_ZONES)) for i in range(N_ZONES))
    return ThreatChain(
        xt=zeros,
        g=zeros,
        n_actions=tuple(0 for _ in range(N_ZONES)),
        A=eye,
        xg_source="fallback",
        xg_fingerprint="",
        n_matches=1,
        match_ids=("rank-1",),
        n_excluded=0,
        coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
    )


def _chain_with_bins(*values: tuple[int, float]) -> ThreatChain:
    xt = [0.0] * N_ZONES
    for index, value in values:
        xt[index] = value
    base = _zero_chain()
    return ThreatChain(
        xt=tuple(xt),
        g=base.g,
        n_actions=base.n_actions,
        A=base.A,
        xg_source="fallback",
        xg_fingerprint="",
        n_matches=1,
        match_ids=("rank-1",),
        n_excluded=0,
        coverage=base.coverage,
    )


def _write_rank_match(tmp_path: Path) -> None:
    home = ",".join(["p-b", "p-a", "p-z", * [f"p-{i}" for i in range(3, 11)]])
    away = ",".join(f"q-{i}" for i in range(11))
    slots = "1,2,3,4,5,6,7,8,9,10,11"

    def ev(eid, seq, type_id, team, player, x, y, outcome=None, quals=None, period=1, minute=10):
        row = {
            "event_id": eid,
            "seq": seq,
            "period": period,
            "minute": minute,
            "second": 0,
            "type_id": type_id,
            "team_id": team,
            "player_id": player,
            "x": x,
            "y": y,
            "qualifiers": quals or [],
        }
        if outcome is not None:
            row["outcome"] = outcome
        return row

    # StatsBomb x=1 → Opta 1/1.2. y=1 → Opta 98.75. y=7 → 91.25. y=14 → 82.5.
    events = [
        ev("sh", 0, 34, "t-home", None, 0, 0, period=16, minute=0, quals=[
            {"qualifierId": 30, "value": home},
            {"qualifierId": 131, "value": slots},
        ]),
        ev("sa", 1, 34, "t-away", None, 0, 0, period=16, minute=0, quals=[
            {"qualifierId": 30, "value": away},
            {"qualifierId": 131, "value": slots},
        ]),
        ev("pb", 2, 1, "t-home", "p-b", 1 / 1.2, 98.75, outcome=1, quals=[
            {"qualifierId": 140, "value": str(1 / 1.2)},
            {"qualifierId": 141, "value": "91.25"},
        ]),
        ev("pa", 3, 1, "t-home", "p-a", 1 / 1.2, 98.75, outcome=1, minute=12, quals=[
            {"qualifierId": 140, "value": str(1 / 1.2)},
            {"qualifierId": 141, "value": "82.5"},
        ]),
        ev("end", 4, 30, "t-home", None, 0, 0, period=2, minute=90),
    ]
    payload = {
        "source": "scoresway-matchevent",
        "source_match_id": "rank-1",
        "source_tournament_id": "xt-rank",
        "season_slug": "xt-rank",
        "kickoff_date": "2026-06-01",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "coverage": "complete",
        "quality_flags": [],
        "provenance": {
            "match_url": "https://example.com/rank",
            "feed": "api.performfeed.com/soccerdata/matchevent",
            "extracted_at": "2026-06-01T12:00:00+00:00",
            "raw_relpath": "raw/rank.json",
            "raw_sha256": "0" * 64,
        },
        "events": events,
    }
    path = (
        tmp_path
        / "events"
        / "xt-rank"
        / "home-fc"
        / "away-fc"
        / "2026-06-01"
        / "rank-1.events.json"
    )
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_ranking_sorts_by_unrounded_total_then_id(tmp_path: Path) -> None:
    _write_rank_match(tmp_path)
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    PlayerRegistry.get_instance()._cache.clear()
    # bin 0 → bin 1 is +0.0006; bin 0 → bin 2 is +0.0005. Both publish as 0.001.
    chain = _chain_with_bins((1, 0.0006), (2, 0.0005))
    table = lpf.analytics.analyze_xt_ranking(
        chain, "home-fc", torneo="xt-rank", partido="rank-1"
    )
    ids = [row["jugador_id"] for row in table["rows"]]
    assert ids[0] == "p-b"
    assert ids[1] == "p-a"
    assert table["rows"][0]["value_published"] == "0.001"
    assert table["rows"][1]["value_published"] == "0.001"
    assert table["rows"][0]["total"] > table["rows"][1]["total"]
    zeros = [row for row in table["rows"] if row["jugador_id"] == "p-z"]
    assert zeros and zeros[0]["value"] == 0.0
    assert zeros[0]["matches"] == 1
    assert "q-0" not in ids


def test_ranking_rejects_jugador(tmp_path: Path) -> None:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    chain, _metrics = lpf.analytics.fit_xt_chain()
    import pytest

    with pytest.raises(ValueError, match="scope"):
        lpf.analytics.analyze_xt_ranking(
            chain, "home-fc", torneo="xt-torneo", jugador="xt-h01"
        )


def test_fixture_ranking_includes_a_zero(tmp_path: Path) -> None:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    lpf.analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    PlayerRegistry.get_instance()._cache.clear()
    chain, _metrics = lpf.analytics.fit_xt_chain()
    table = lpf.analytics.analyze_xt_ranking(
        chain, "home-fc", torneo="xt-torneo", partido="xt_match_001"
    )
    by_id = {row["jugador_id"]: row for row in table["rows"]}
    assert by_id["xt-h03"]["value_published"] == "0.000"
    assert by_id["xt-h03"]["value_published"] == format_published(by_id["xt-h03"]["value"])
    totals = [row["total"] for row in table["rows"]]
    assert totals == sorted(totals, reverse=True)
