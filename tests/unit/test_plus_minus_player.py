"""Unit tests for ``analyze_plus_minus_player`` (T016)."""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.models.plus_minus import PlusMinusModel
from lpf.core.coverage import CoverageSummary

_COVERAGE = CoverageSummary(complete=2, partial=0, missing=0, unknown=0, total=2)


def _model(ratings: dict[str, float], minutes: dict[str, float]) -> PlusMinusModel:
    return PlusMinusModel(
        scope="plus-minus-torneo",
        lambda_=1.0,
        lambda_search="skipped_small_sample",
        lambda_domain=(1e-4, 100.0),
        home_advantage=0.1,
        ratings=ratings,
        minutes=minutes,
        random_state=42,
        coverage=_COVERAGE,
        n_matches=2,
        n_segments=3,
        n_players=len(ratings),
    )


def _starter_bench() -> PlusMinusModel:
    return _model(
        {"pm-h01": 0.4, "pm-h12": -0.1},
        {"pm-h01": 600.0, "pm-h12": 90.0},
    )


def _write_players(tmp_path: Path) -> None:
    payload = """W000000000000000000000000000000000000000000000000000000000000000000({
    "squad": [
        {
            "contestantId": "team-pm-home",
            "contestantName": "Home FC",
            "contestantClubName": "Home FC",
            "contestantShortName": "Home",
            "person": [
                {
                    "id": "pm-h01",
                    "firstName": "Ana",
                    "lastName": "Titular",
                    "matchName": "A. Titular",
                    "position": "Midfielder",
                    "shirtNumber": 8
                },
                {
                    "id": "pm-h12",
                    "firstName": "Beto",
                    "lastName": "Suplente",
                    "matchName": "B. Suplente",
                    "position": "Midfielder",
                    "shirtNumber": 18
                },
                {
                    "id": "pm-twin-a",
                    "firstName": "Luis",
                    "lastName": "Gomez",
                    "matchName": "L. Gomez",
                    "position": "Defender",
                    "shirtNumber": 4
                },
                {
                    "id": "pm-twin-b",
                    "firstName": "Marcos",
                    "lastName": "Gomez",
                    "matchName": "M. Gomez",
                    "position": "Defender",
                    "shirtNumber": 5
                }
            ]
        }
    ]
})"""
    path = tmp_path / "players" / "players_2026.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")


def test_query_by_id_and_unique_name(tmp_path: Path):
    _write_players(tmp_path)
    lpf.analytics.configure(data_root=tmp_path)
    model = _starter_bench()
    by_id = lpf.analytics.analyze_plus_minus_player("pm-h01", model=model)
    by_name = lpf.analytics.analyze_plus_minus_player("A. Titular", model=model)
    assert by_id["rating"] == pytest.approx(0.4)
    assert by_id["publicable"] is True
    assert by_id["jugador_id"] == "pm-h01"
    assert by_name["jugador_id"] == "pm-h01"


def test_low_minutes_returns_rating_not_publicable():
    row = lpf.analytics.analyze_plus_minus_player("pm-h12", model=_starter_bench())
    assert row["rating"] == pytest.approx(-0.1)
    assert row["publicable"] is False
    assert row["minutes"] == pytest.approx(90.0)


def test_missing_player_raises():
    model = _model({"pm-h01": 0.4}, {"pm-h01": 600.0})
    with pytest.raises(ValueError, match="not found|not in this plus-minus"):
        lpf.analytics.analyze_plus_minus_player("pm-ghost", model=model)


def test_wrong_model_type_raises():
    with pytest.raises(TypeError):
        lpf.analytics.analyze_plus_minus_player("pm-h01", model=object())  # type: ignore[arg-type]


def test_ambiguous_name_raises(tmp_path: Path):
    _write_players(tmp_path)
    lpf.analytics.configure(data_root=tmp_path)
    model = _model(
        {"pm-twin-a": 0.1, "pm-twin-b": 0.2},
        {"pm-twin-a": 600.0, "pm-twin-b": 600.0},
    )
    with pytest.raises(ValueError, match="Ambiguous"):
        lpf.analytics.analyze_plus_minus_player("Gomez", model=model)


def test_query_does_not_refit(monkeypatch: pytest.MonkeyPatch):
    from lpf.analytics.analysis.plus_minus import PlusMinusAnalyzer

    def _boom(*args, **kwargs):
        raise AssertionError("query must not re-train")

    monkeypatch.setattr(PlusMinusAnalyzer, "fit", _boom)
    model = _model({"pm-h01": 0.3}, {"pm-h01": 600.0})
    row = lpf.analytics.analyze_plus_minus_player("pm-h01", model=model)
    assert row["rating"] == pytest.approx(0.3)
