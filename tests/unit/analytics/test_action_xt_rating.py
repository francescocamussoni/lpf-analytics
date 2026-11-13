"""Unit tests for analyze_action_xt_rating."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import lpf.analytics as analytics
from event_layout import configure_matches


@pytest.fixture()
def fitted(tmp_path: Path):
    configure_matches(tmp_path, "axt_match_001")
    model, _ = analytics.fit_action_xt(random_state=42)
    return model


@pytest.fixture()
def fitted_tournament(tmp_path: Path):
    configure_matches(tmp_path, "axt_match_001", "axt_match_002")
    model, _ = analytics.fit_action_xt(random_state=42)
    return model


def test_match_rating_no_400_threshold(fitted) -> None:
    table = analytics.analyze_action_xt_rating(
        fitted,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    assert table["scope"] == "match"
    assert table["minutes_threshold"] == 0.0


def test_tournament_rating_shape(fitted_tournament) -> None:
    table = analytics.analyze_action_xt_rating(
        fitted_tournament, anio=2026, torneo="apertura"
    )
    assert table["scope"] == "tournament"
    assert table["minutes_threshold"] == 400.0
    # fixture players may sit under 400' — empty list is allowed
    assert isinstance(table["rows"], list)


def test_rating_resolves_squad_match_name(fitted, tmp_path: Path) -> None:
    payload = """W000000000000000000000000000000000000000000000000000000000000000000({
    "squad": [
        {
            "contestantId": "home",
            "person": [
                {
                    "id": "xt-h10",
                    "lastName": "Campaz",
                    "matchName": "A. Campaz"
                }
            ]
        }
    ]
})"""
    path = tmp_path / "data" / "players" / "players_2026.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    table = analytics.analyze_action_xt_rating(
        fitted,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    named = [row for row in table["rows"] if row["jugador_id"] == "xt-h10"]
    assert named
    assert named[0]["jugador_name"] == "A. Campaz"
