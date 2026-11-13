"""Unit tests for analyze_action_xt_rating."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import lpf.analytics as analytics

_FIXTURES = (
    Path(__file__).resolve().parents[2] / "fixtures" / "events" / "action-xt-torneo"
)


@pytest.fixture()
def fitted(tmp_path: Path):
    shutil.copytree(_FIXTURES, tmp_path / "events" / "action-xt-torneo")
    analytics.configure(data_root=tmp_path)
    model, _ = analytics.fit_action_xt(random_state=42)
    return model


def test_match_rating_no_400_threshold(fitted) -> None:
    table = analytics.analyze_action_xt_rating(
        fitted,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
    )
    assert table["scope"] == "match"
    assert table["minutes_threshold"] == 0.0


def test_tournament_rating_shape(fitted) -> None:
    table = analytics.analyze_action_xt_rating(fitted, torneo="action-xt-torneo")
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
    path = tmp_path / "players" / "players_2026.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    table = analytics.analyze_action_xt_rating(
        fitted,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
    )
    named = [row for row in table["rows"] if row["jugador_id"] == "xt-h10"]
    assert named
    assert named[0]["jugador_name"] == "A. Campaz"
