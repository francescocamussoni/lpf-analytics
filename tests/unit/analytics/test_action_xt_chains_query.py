"""Unit tests for analyze_action_xt_chains."""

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


def test_match_top_n(fitted) -> None:
    table = analytics.analyze_action_xt_chains(
        fitted,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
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
            torneo="action-xt-torneo",
            equipo="home-fc",
            rival="away-fc",
            fecha="2026-08-01",
            n=0,
        )


def test_tournament_scope(fitted) -> None:
    table = analytics.analyze_action_xt_chains(
        fitted, torneo="action-xt-torneo", n=10
    )
    assert table["scope"] == "tournament"
    assert table["n_returned"] >= 1


def test_club_without_tournament_fails(fitted) -> None:
    with pytest.raises(ValueError, match="torneo"):
        analytics.analyze_action_xt_chains(fitted, equipo="home-fc")


def test_goal_end_filter_only_goals(fitted) -> None:
    table = analytics.analyze_action_xt_chains(
        fitted,
        torneo="action-xt-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-08-01",
        n=20,
        goal_end=True,
    )
    assert all(row["goal_end"] for row in table["chains"])


def test_plot_goal_end_multi_or_empty(fitted) -> None:
    from lpf.analytics.viz.action_xt import plot_action_xt_chain_ranks

    try:
        bundle = plot_action_xt_chain_ranks(
            fitted,
            torneo="action-xt-torneo",
            equipo="home-fc",
            rival="away-fc",
            fecha="2026-08-01",
            n=20,
            goal_end=True,
        )
    except ValueError as exc:
        assert "no chains" in str(exc)
        return
    assert bundle["n_returned"] >= 1
    assert all(plot["figure"] is not None for plot in bundle["plots"])
