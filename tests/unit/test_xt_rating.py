"""Tournament rating from a frozen position surface."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from lpf import analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.models.xt import N_ZONES, ThreatSurface, format_published, zone_index
from lpf.core.coverage import CoverageSummary

from event_layout import configure_matches


def _zeros() -> ThreatSurface:
    zeros = tuple(0.0 for _ in range(N_ZONES))
    counts = tuple(0 for _ in range(N_ZONES))
    row = tuple(0.0 for _ in range(N_ZONES))
    return ThreatSurface(
        xt=zeros,
        move_probability=zeros,
        shot_probability=zeros,
        goal_probability=zeros,
        transition=tuple(row for _ in range(N_ZONES)),
        move_count=counts,
        shot_count=counts,
        goal_count=counts,
        n_matches=1,
        match_ids=("m",),
        n_excluded=0,
        coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
    )


@pytest.fixture
def xt_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    return configure_matches(
        tmp_path, "xt_match_001", "xt_match_002", "xt_match_100", "xt_match_500"
    )


def test_rating_weights_possession_by_minutes(xt_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    real = analytics.fit_xt_surface

    def _spy(*args: object, **kwargs: object) -> object:
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(analytics, "fit_xt_surface", _spy)
    surface, _metrics = real()
    calls["n"] = 0
    table = analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura")
    assert calls["n"] == 0
    assert table["torneo"] == "apertura"
    assert table["minutes_threshold"] == 400
    row = next(item for item in table["rows"] if item["jugador_id"] == "xt-h01")
    assert row["minutes"] == pytest.approx(600)
    assert row["possession"] == pytest.approx((100 * 0.20 + 500 * 0.60) / 600)
    assert row["rating"] == pytest.approx(
        (row["xt_added"] / row["possession"]) * 90 / row["minutes"]
    )
    assert row["rating_published"] == format_published(row["rating"])
    assert row["xt_added_published"] == format_published(row["xt_added"])
    quiet = next(item for item in table["rows"] if item["jugador_id"] == "xt-h11")
    assert quiet["minutes"] > 400
    assert quiet["xt_added"] == 0
    assert quiet["rating"] == 0
    assert quiet["rating_published"] == "0.000"
    ids = [item["jugador_id"] for item in table["rows"]]
    assert "xt-exact" not in ids
    ordered = sorted(
        table["rows"],
        key=lambda item: (-item["rating"], -item["minutes"], item["jugador_id"]),
    )
    assert [item["jugador_id"] for item in table["rows"]] == [item["jugador_id"] for item in ordered]
    with pytest.raises(ValueError):
        analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura", partido="xt_match_001")
    with pytest.raises(ValueError):
        analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura", jugador="xt-exact")


def test_equipo_keeps_only_that_club(xt_root: Path) -> None:
    surface = _zeros()
    home = analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura", equipo="home-fc")
    away = analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura", equipo="away-fc")
    home_ids = {row["jugador_id"] for row in home["rows"]}
    away_ids = {row["jugador_id"] for row in away["rows"]}
    assert home["equipo"] == "home-fc"
    assert "xt-h01" in home_ids
    assert "xt-h01" not in away_ids
    assert home_ids.isdisjoint(away_ids)
    row = next(item for item in home["rows"] if item["jugador_id"] == "xt-h01")
    assert row["minutes"] == pytest.approx(600)
    with pytest.raises(ValueError, match="equipo"):
        analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura", equipo="nadie")


def test_named_player_with_zero_possession_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    season = tmp_path / "events" / "2026" / "apertura" / "home-fc" / "away-fc" / "fecha-01"
    season.mkdir(parents=True)
    xi_h = ",".join(["xt-empty"] + [f"xt-h{i:02d}" for i in range(2, 12)])
    xi_a = ",".join(f"xt-a{i:02d}" for i in range(1, 12))
    payload = {
        "source_match_id": "xt_match_empty",
        "season_slug": "apertura",
        "anio": "2026",
        "torneo": "apertura",
        "jornada": "fecha-01",
        "kickoff_date": "2026-08-01",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "coverage": "complete",
        "events": [
            {
                "event_id": "setup-h",
                "seq": 0,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "team_id": "t-home",
                "player_id": None,
                "x": 0,
                "y": 0,
                "qualifiers": [
                    {"qualifierId": 30, "value": xi_h},
                    {"qualifierId": 131, "value": "1,2,3,4,5,6,7,8,9,10,11"},
                ],
            },
            {
                "event_id": "setup-a",
                "seq": 1,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "team_id": "t-away",
                "player_id": None,
                "x": 0,
                "y": 0,
                "qualifiers": [
                    {"qualifierId": 30, "value": xi_a},
                    {"qualifierId": 131, "value": "1,2,3,4,5,6,7,8,9,10,11"},
                ],
            },
            {
                "event_id": "p-end",
                "seq": 2,
                "period": 2,
                "minute": 500,
                "second": 0,
                "type_id": 30,
                "team_id": "t-home",
                "player_id": None,
                "x": 0,
                "y": 0,
                "qualifiers": [],
            },
        ],
    }
    (season / "xt_match_empty.events.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    with pytest.raises(ValueError):
        analytics.analyze_xt_rating(
            _zeros(), anio=2026, torneo="apertura", jugador="xt-empty"
        )


def _surface_at(zone: int, value: float) -> ThreatSurface:
    xt = [0.0] * N_ZONES
    xt[zone] = value
    zeros = tuple(0.0 for _ in range(N_ZONES))
    counts = tuple(0 for _ in range(N_ZONES))
    row = tuple(0.0 for _ in range(N_ZONES))
    return ThreatSurface(
        xt=tuple(xt),
        move_probability=zeros,
        shot_probability=zeros,
        goal_probability=zeros,
        transition=tuple(row for _ in range(N_ZONES)),
        move_count=counts,
        shot_count=counts,
        goal_count=counts,
        n_matches=1,
        match_ids=("m",),
        n_excluded=0,
        coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
    )


def _install_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: list[dict[str, object]]
) -> None:
    season = tmp_path / "events" / "2026" / "apertura" / "home-fc" / "away-fc" / "fecha-01"
    season.mkdir(parents=True)
    xi_h = ",".join(["xt-empty", "xt-mate"] + [f"xt-h{i:02d}" for i in range(3, 12)])
    xi_a = ",".join(f"xt-a{i:02d}" for i in range(1, 12))
    payload = {
        "source_match_id": "xt_match_credit",
        "season_slug": "apertura",
        "anio": "2026",
        "torneo": "apertura",
        "jornada": "fecha-01",
        "kickoff_date": "2026-08-01",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "coverage": "complete",
        "events": [
            {
                "event_id": "setup-h",
                "seq": 0,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "team_id": "t-home",
                "player_id": None,
                "x": 0,
                "y": 0,
                "qualifiers": [
                    {"qualifierId": 30, "value": xi_h},
                    {"qualifierId": 131, "value": "1,2,3,4,5,6,7,8,9,10,11"},
                ],
            },
            {
                "event_id": "setup-a",
                "seq": 1,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "team_id": "t-away",
                "player_id": None,
                "x": 0,
                "y": 0,
                "qualifiers": [
                    {"qualifierId": 30, "value": xi_a},
                    {"qualifierId": 131, "value": "1,2,3,4,5,6,7,8,9,10,11"},
                ],
            },
            *events,
            {
                "event_id": "p-end",
                "seq": 90,
                "period": 2,
                "minute": 500,
                "second": 0,
                "type_id": 30,
                "team_id": "t-home",
                "player_id": None,
                "x": 0,
                "y": 0,
                "qualifiers": [],
            },
        ],
    }
    (season / "xt_match_credit.events.json").write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()


def test_net_credit_subtracts_a_failed_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_match(
        tmp_path,
        monkeypatch,
        [
            {
                "event_id": "pass-fail",
                "seq": 2,
                "period": 1,
                "minute": 10,
                "second": 0,
                "type_id": 1,
                "team_id": "t-home",
                "player_id": "xt-empty",
                "x": 10,
                "y": 50,
                "outcome": 0,
                "qualifiers": [],
            }
        ],
    )
    zone = zone_index(10.5, 34.0)
    assert zone is not None
    surface = _surface_at(zone, 0.4)
    added = analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura", jugador="xt-empty")
    net = analytics.analyze_xt_rating(
        surface, anio=2026, torneo="apertura", jugador="xt-empty", credit="net"
    )
    assert added["rows"][0]["xt_added"] == pytest.approx(0.0)
    assert net["rows"][0]["xt_added"] == pytest.approx(-0.4)
    with pytest.raises(ValueError, match="credit"):
        analytics.analyze_xt_rating(
            surface, anio=2026, torneo="apertura", jugador="xt-empty", credit="gross"
        )


def test_carry_credits_the_next_player(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_match(
        tmp_path,
        monkeypatch,
        [
            {
                "event_id": "pass-ok",
                "seq": 2,
                "period": 1,
                "minute": 10,
                "second": 0,
                "type_id": 1,
                "team_id": "t-home",
                "player_id": "xt-empty",
                "x": 10,
                "y": 50,
                "outcome": 1,
                "qualifiers": [
                    {"qualifierId": 140, "value": "40"},
                    {"qualifierId": 141, "value": "50"},
                ],
            },
            {
                "event_id": "touch",
                "seq": 3,
                "period": 1,
                "minute": 11,
                "second": 0,
                "type_id": 61,
                "team_id": "t-home",
                "player_id": "xt-mate",
                "x": 80,
                "y": 50,
                "qualifiers": [],
            },
        ],
    )
    start = zone_index(10.5, 34.0)
    middle = zone_index(42.0, 34.0)
    end = zone_index(84.0, 34.0)
    assert start is not None and middle is not None and end is not None
    xt = [0.0] * N_ZONES
    xt[start] = 0.2
    xt[middle] = 0.2
    xt[end] = 0.6
    zeros = tuple(0.0 for _ in range(N_ZONES))
    counts = tuple(0 for _ in range(N_ZONES))
    row = tuple(0.0 for _ in range(N_ZONES))
    surface = ThreatSurface(
        xt=tuple(xt),
        move_probability=zeros,
        shot_probability=zeros,
        goal_probability=zeros,
        transition=tuple(row for _ in range(N_ZONES)),
        move_count=counts,
        shot_count=counts,
        goal_count=counts,
        n_matches=1,
        match_ids=("m",),
        n_excluded=0,
        coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
    )
    table = analytics.analyze_xt_rating(surface, anio=2026, torneo="apertura")
    by_id = {item["jugador_id"]: item for item in table["rows"]}
    assert by_id["xt-empty"]["xt_added"] == pytest.approx(0.0)
    assert by_id["xt-mate"]["xt_added"] == pytest.approx(0.4)
