"""Unit tests for ``analyze_plus_minus_ranking`` (T022)."""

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


def test_ranking_keeps_only_publicable_sorted():
    model = _model(
        {"pm-a": 0.2, "pm-b": 0.5, "pm-c": 0.9},
        {"pm-a": 600.0, "pm-b": 90.0, "pm-c": 700.0},
    )
    table = lpf.analytics.analyze_plus_minus_ranking(model=model)
    ids = [row["jugador_id"] for row in table["rows"]]
    assert ids == ["pm-c", "pm-a"]
    assert table["n_publicable"] == 2
    assert all(row["minutes"] >= 540.0 for row in table["rows"])
    ratings = [row["rating"] for row in table["rows"]]
    assert ratings == sorted(ratings, reverse=True)


def test_ranking_tie_breaks_on_minutes_then_id():
    model = _model(
        {"pm-z": 0.3, "pm-a": 0.3, "pm-m": 0.3},
        {"pm-z": 600.0, "pm-a": 800.0, "pm-m": 600.0},
    )
    table = lpf.analytics.analyze_plus_minus_ranking(model=model)
    ids = [row["jugador_id"] for row in table["rows"]]
    assert ids == ["pm-a", "pm-m", "pm-z"]


def test_ranking_row_matches_player_query():
    model = _model(
        {"pm-h01": 0.4, "pm-h12": -0.1},
        {"pm-h01": 600.0, "pm-h12": 90.0},
    )
    table = lpf.analytics.analyze_plus_minus_ranking(model=model)
    assert len(table["rows"]) == 1
    row = table["rows"][0]
    queried = lpf.analytics.analyze_plus_minus_player("pm-h01", model=model)
    assert row["rating"] == queried["rating"]
    assert row["minutes"] == queried["minutes"]
    assert row["jugador_id"] == queried["jugador_id"]


def test_ranking_empty_when_nobody_publicable():
    model = _model({"pm-h12": -0.1}, {"pm-h12": 90.0})
    table = lpf.analytics.analyze_plus_minus_ranking(model=model)
    assert table["rows"] == []
    assert table["n_publicable"] == 0


def test_ranking_wrong_model_type_raises():
    with pytest.raises(TypeError):
        lpf.analytics.analyze_plus_minus_ranking(model=object())  # type: ignore[arg-type]


def test_ranking_loads_squad_files_for_names(monkeypatch: pytest.MonkeyPatch):
    from lpf.analytics.analysis import plus_minus as pm
    from lpf.analytics.data.player_registry import PlayerRegistry

    calls: list[int] = []

    def _load(self, year: int) -> None:
        calls.append(year)

    monkeypatch.setattr(PlayerRegistry, "load", _load)
    monkeypatch.setattr(
        PlayerRegistry,
        "get_name",
        lambda self, player_id, year=None: f"Name {player_id}",
    )
    monkeypatch.setattr(pm, "_SQUAD_YEARS", (2025, 2026))
    table = lpf.analytics.analyze_plus_minus_ranking(
        model=_model({"pm-h01": 0.3}, {"pm-h01": 600.0})
    )
    assert calls == [2025, 2026]
    assert table["rows"][0]["jugador_name"] == "Name pm-h01"


def test_ranking_does_not_refit(monkeypatch: pytest.MonkeyPatch):
    from lpf.analytics.analysis.plus_minus import PlusMinusAnalyzer

    def _boom(*args, **kwargs):
        raise AssertionError("ranking must not re-train")

    monkeypatch.setattr(PlusMinusAnalyzer, "fit", _boom)
    model = _model({"pm-h01": 0.3}, {"pm-h01": 600.0})
    table = lpf.analytics.analyze_plus_minus_ranking(model=model)
    assert table["n_publicable"] == 1


def test_equipo_rejected_as_alcance_error():
    from lpf.cli.analytics import _reject_plus_minus_match_filters

    with pytest.raises(ValueError, match="alcance"):
        _reject_plus_minus_match_filters(equipo="boca-juniors")


def test_ranking_csv_writer_orders_publicables(tmp_path: Path):
    from lpf.cli.analytics import _persist_plus_minus_ranking_csv

    path = tmp_path / "ranking.csv"
    written = _persist_plus_minus_ranking_csv(
        {
            "rows": [
                {
                    "jugador_id": "pm-c",
                    "jugador_name": "C",
                    "rating": 0.9,
                    "minutes": 700.0,
                },
                {
                    "jugador_id": "pm-a",
                    "jugador_name": "A",
                    "rating": 0.2,
                    "minutes": 600.0,
                },
            ]
        },
        path,
    )
    text = written.read_text(encoding="utf-8")
    lines = text.strip().splitlines()
    assert lines[0] == "rank,jugador_id,jugador,rating,minutes"
    assert lines[1].startswith("1,pm-c,C,")
    assert lines[2].startswith("2,pm-a,A,")
