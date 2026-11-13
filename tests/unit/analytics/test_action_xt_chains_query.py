"""Unit tests for analyze_action_xt_chains."""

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


def test_match_top_n(fitted) -> None:
    table = analytics.analyze_action_xt_chains(
        fitted,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
        n=3,
    )
    assert table["scope"] == "match"
    assert table["n_returned"] <= 3
    dangers = [row["danger"] for row in table["chains"]]
    assert dangers == sorted(dangers, reverse=True)


def test_n_must_be_positive(fitted) -> None:
    with pytest.raises(ValueError, match="positive"):
        analytics.analyze_action_xt_chains(
            fitted,
            anio=2026,
            torneo="apertura",
            equipo="home-fc",
            rival="away-fc",
            n=0,
        )


def test_tournament_scope(fitted_tournament) -> None:
    table = analytics.analyze_action_xt_chains(
        fitted_tournament, anio=2026, torneo="apertura", n=10
    )
    assert table["scope"] == "tournament"
    assert table["n_returned"] >= 1


def test_club_without_tournament_fails(fitted) -> None:
    with pytest.raises(ValueError, match="torneo"):
        analytics.analyze_action_xt_chains(fitted, equipo="home-fc")


def test_goal_end_filter_only_goals(fitted) -> None:
    table = analytics.analyze_action_xt_chains(
        fitted,
        anio=2026,
        torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
        n=20,
        goal_end=True,
    )
    assert all(row["goal_end"] for row in table["chains"])


def test_plot_goal_end_multi_or_empty(fitted) -> None:
    from lpf.analytics.viz.action_xt import plot_action_xt_chain_ranks

    try:
        bundle = plot_action_xt_chain_ranks(
            fitted,
            anio=2026,
            torneo="apertura",
            equipo="home-fc",
            rival="away-fc",
            n=20,
            goal_end=True,
        )
    except ValueError as exc:
        assert "no chains" in str(exc)
        return
    assert bundle["n_returned"] >= 1
    assert all(plot["figure"] is not None for plot in bundle["plots"])
