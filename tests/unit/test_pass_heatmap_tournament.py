"""US2: tournament scope and attack-right orientation (T017)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from mplsoccer import Pitch

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_statsbomb_x
from lpf.analytics.viz.pass_heatmap import PassHeatmap
from lpf.analytics.viz.shot_map import plot_x


@pytest.fixture(autouse=True)
def _configure_fixtures(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_tournament_aggregates_at_least_two_matches() -> None:
    result = PassHeatmap().tournament(
        torneo="pass-heatmap-torneo",
        equipo="home-fc",
    )
    try:
        assert result["scope"] == "club-tournament"
        assert result["matches_aggregated"] >= 2
        assert result["total_passes"] == 10
        assert result["cobertura_incompleta"] is True
    finally:
        _close(result)


def test_tournament_uses_identity_orientation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, list[float]] = {}
    original = Pitch.bin_statistic

    def spy(self, x, y, *args, **kwargs):  # type: ignore[no-untyped-def]
        captured["x"] = [float(value) for value in x]
        return original(self, x, y, *args, **kwargs)

    monkeypatch.setattr(Pitch, "bin_statistic", spy)
    result = PassHeatmap().tournament(
        torneo="pass-heatmap-torneo",
        equipo="home-fc",
    )
    try:
        home_x = to_statsbomb_x(30.0)
        away_x = to_statsbomb_x(22.0)
        assert home_x is not None and away_x is not None
        assert captured["x"][0] == home_x
        assert away_x in captured["x"]
        assert captured["x"][0] != plot_x(home_x, venue="home")
    finally:
        _close(result)


def test_fixture_with_rival_and_fecha_is_not_tournament() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    try:
        assert result["scope"] == "club-match"
        assert result["matches_aggregated"] == 1
    finally:
        _close(result)


def test_tournament_without_matches_raises() -> None:
    with pytest.raises(FileNotFoundError):
        PassHeatmap().tournament(torneo="pass-heatmap-torneo", equipo="ghost-fc")


def test_xor_rival_without_fecha_raises() -> None:
    with pytest.raises(ValueError, match="rival y fecha"):
        lpf.analytics.plot_pass_heatmap(
            "home-fc",
            torneo="pass-heatmap-torneo",
            rival="away-fc",
        )


def test_xor_fecha_without_rival_raises() -> None:
    with pytest.raises(ValueError, match="rival y fecha"):
        lpf.analytics.plot_pass_heatmap(
            "home-fc",
            torneo="pass-heatmap-torneo",
            fecha="2026-06-10",
        )
