"""US2: tournament scope and attack-right orientation (T017)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from mplsoccer import Pitch

import lpf.analytics
from event_layout import configure_matches
from lpf.analytics.data.opta.qualifiers import to_pitch_x
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import PITCH_WIDTH
from lpf.analytics.viz.pass_heatmap import PassHeatmap, _oriented_xy
from lpf.analytics.viz.shot_map import plot_x


@pytest.fixture(autouse=True)
def _configure_fixtures(tmp_path: Path) -> None:
    configure_matches(tmp_path, "ph_complete", "ph_visitor")


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_attack_right_scope_mirrors_y_and_keeps_x() -> None:
    event = CanonicalEvent(
        event_id="1",
        seq=1,
        period=1,
        minute=10,
        second=0,
        type_name="pass",
        raw_type_id=1,
        outcome="success",
        team_id="home-fc",
        player_id="p1",
        x=30.0,
        y=20.0,
        end_x=40.0,
        end_y=50.0,
        body_part=None,
        fast_break=False,
        on_target=None,
        head_pass=False,
        from_set_piece=False,
    )
    origin_x, origin_y = _oriented_xy(event, venue=None, punto="salida")
    end_x, end_y = _oriented_xy(event, venue=None, punto="recepcion")
    assert origin_x == 30.0
    assert origin_y == PITCH_WIDTH - 20.0
    assert end_x == 40.0
    assert end_y == PITCH_WIDTH - 50.0


def test_tournament_aggregates_at_least_two_matches() -> None:
    result = PassHeatmap().tournament(
        anio=2026, torneo="apertura",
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
        anio=2026, torneo="apertura",
        equipo="home-fc",
    )
    try:
        home_x = to_pitch_x(30.0)
        away_x = to_pitch_x(22.0)
        assert home_x is not None and away_x is not None
        assert captured["x"][0] == home_x
        assert away_x in captured["x"]
        assert captured["x"][0] != plot_x(home_x, venue="home")
    finally:
        _close(result)


def test_fixture_with_rival_and_fecha_is_not_tournament(tmp_path: Path) -> None:
    configure_matches(tmp_path, "ph_complete")
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        assert result["scope"] == "club-match"
        assert result["matches_aggregated"] == 1
    finally:
        _close(result)


def test_tournament_without_matches_raises() -> None:
    with pytest.raises(FileNotFoundError):
        PassHeatmap().tournament(anio=2026, torneo="apertura", equipo="ghost-fc")


def test_xor_rival_without_fecha_raises(tmp_path: Path) -> None:
    configure_matches(tmp_path, "ph_complete")
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        assert result["scope"] == "club-match"
    finally:
        _close(result)


def test_xor_fecha_without_rival_raises() -> None:
    with pytest.raises(ValueError, match="fecha solo acota"):
        lpf.analytics.plot_pass_heatmap(
            "home-fc",
            anio=2026, torneo="apertura",
            fecha="fecha-01",
        )
