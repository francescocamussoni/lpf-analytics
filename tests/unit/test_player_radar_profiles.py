"""Position profiles and Opta labels."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pr_match_001', 'pr_match_002', 'pr_match_003', 'pr_match_004', 'pr_match_005', 'pr_match_006')


def test_striker_and_centre_back_use_distinct_axes():
    striker = lpf.analytics.analyze_radar_player(
        "home-fc",
        anio=2026, torneo="apertura",
        jugador="R. Striker",
    )
    centre = lpf.analytics.analyze_radar_player(
        "home-fc",
        anio=2026, torneo="apertura",
        jugador="R. Centre",
    )
    assert striker["position_group"] == "delantero"
    assert centre["position_group"] == "central"
    s_keys = [axis["key"] for axis in striker["axes"]]
    c_keys = [axis["key"] for axis in centre["axes"]]
    assert s_keys != c_keys
    blob = " ".join(axis["label"] for axis in striker["axes"] + centre["axes"])
    assert "Presion" not in blob
    assert "Pressure" not in blob
    assert "Desafíos/entradas" in blob or "Pases largos" in blob


def test_metric_label_wraps_at_spaces_not_every_word():
    from lpf.analytics.viz.player_radar import _wrap_metric_label

    assert _wrap_metric_label("Entradas") == "Entradas"
    wrapped = _wrap_metric_label("xG asistido en juego abierto")
    assert "\n" in wrapped
    assert wrapped.count("\n") <= 2
    assert "xG\nasistido\nen\njuego\nabierto" not in wrapped
    slash = _wrap_metric_label("Desafíos/entradas")
    assert slash in {"Desafíos/\nentradas", "Desafíos/entradas"}


def test_spoke_radius_uses_group_max_and_inverts():
    from lpf.analytics.viz.player_radar import _spoke_radius

    normal = {
        "key": "shots",
        "label": "Tiros",
        "value": 2.0,
        "unit": "per90",
        "percentile": 50,
        "inverted": False,
        "cohort_mean": 2.0,
        "cohort_min": 0.5,
        "cohort_max": 4.0,
        "peers": [0.5, 2.0, 4.0],
    }
    assert _spoke_radius(normal) == pytest.approx(0.5)
    at_max = {**normal, "value": 4.0}
    assert _spoke_radius(at_max) == pytest.approx(1.0)
    inverted = {
        **normal,
        "key": "turnovers",
        "inverted": True,
        "value": 1.0,
        "cohort_min": 1.0,
        "cohort_max": 5.0,
    }
    assert _spoke_radius(inverted) == pytest.approx(1.0)
    inverted_worst = {**inverted, "value": 5.0}
    assert _spoke_radius(inverted_worst) == pytest.approx(0.0)


def test_radar_polygon_area_is_max_when_all_radii_are_one():
    from lpf.analytics.viz.player_radar import radar_polygon_area

    n = 10
    filled = [
        {
            "key": f"m{i}",
            "label": f"m{i}",
            "value": 4.0,
            "unit": "per90",
            "percentile": 100,
            "inverted": False,
            "cohort_mean": 2.0,
            "cohort_min": 0.0,
            "cohort_max": 4.0,
            "peers": [0.0, 2.0, 4.0],
        }
        for i in range(n)
    ]
    import numpy as np

    expected = 0.5 * n * np.sin(2.0 * np.pi / n)
    assert radar_polygon_area(filled) == pytest.approx(expected)
    half = [{**axis, "value": 2.0} for axis in filled]
    assert radar_polygon_area(half) < radar_polygon_area(filled)
