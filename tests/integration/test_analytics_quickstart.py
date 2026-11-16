"""Quickstart validation scenarios 0-10 against real LigaArgentina data."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.opta.translator import OptaTranslator

ANIO = 2026
TORNEO_2026 = "clausura"
MATCH_ID = "1cozui22l093mgdx7d0il5bf8"

pytestmark = pytest.mark.requires_real_data


def _events_file(root: Path) -> Path:
    return (
        root
        / "events"
        / str(ANIO)
        / TORNEO_2026
        / "boca-juniors"
        / "gimnasia-mendoza"
        / "fecha-08"
        / f"{MATCH_ID}.events.json"
    )


@pytest.fixture(autouse=True)
def setup_real_data(real_data_root: Path):
    logging.getLogger("root").setLevel(logging.ERROR)
    lpf.analytics.configure(data_root=real_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_scenario_0_configure_from_env(
    monkeypatch: pytest.MonkeyPatch, real_data_root: Path
) -> None:
    from lpf.core.config import DataRootOrigin, get_data_root, reset

    monkeypatch.setenv("LPF_DATA_ROOT", str(real_data_root))
    reset()
    lpf.analytics.configure()  # no-op; cascade reads the env var
    resolution = get_data_root()
    assert resolution.origin == DataRootOrigin.environment
    assert resolution.path == real_data_root.resolve()


def test_scenario_1_shots_team_scope():
    stats = lpf.analytics.analyze_shots(equipo="boca-juniors")
    assert stats["total_shots"] > 0
    assert "xg_sum" in stats
    assert stats["scope"] == "team"


def test_scenario_2_shots_tournament_scope():
    stats = lpf.analytics.analyze_shots(
        equipo="boca-juniors",
        anio=ANIO,
        torneo=TORNEO_2026,
    )
    assert stats["scope"] == "tournament"
    assert stats["total_shots"] > 0


def test_scenario_3_shots_match_with_xg_model():
    model, metrics = lpf.analytics.fit_xg_model(random_state=42, n_trials=2)
    assert metrics["auc_roc"] >= 0.70

    stats = lpf.analytics.analyze_shots(
        equipo="boca-juniors",
        anio=ANIO,
        torneo=TORNEO_2026,
        partido=MATCH_ID,
        xg_model=model,
    )
    assert stats["scope"] == "match"
    assert stats["total_shots"] >= 0


def test_scenario_4_pass_map_single_match():
    stats = lpf.analytics.analyze_passes(
        equipo="boca-juniors",
        partido=MATCH_ID,
        anio=ANIO,
        torneo=TORNEO_2026,
    )
    assert stats["total_passes"] > 0
    assert 0.0 <= stats["completion_rate"] <= 1.0


def test_scenario_5_pass_network_single_match():
    stats = lpf.analytics.analyze_pass_network(
        equipo="boca-juniors",
        partidos=[MATCH_ID],
        anio=ANIO,
        torneo=TORNEO_2026,
    )
    assert len(stats["nodes"]) > 0
    assert stats["matches_aggregated"] == 1
    assert len(stats["top_connections"]) > 0


def test_scenario_6_pass_heatmap_tournament():
    stats = lpf.analytics.analyze_pass_heatmap(
        equipo="belgrano",
        anio=ANIO,
        torneo=TORNEO_2026,
    )
    assert stats["total_passes"] > 0
    assert stats["scope"] == "tournament"
    assert 0 <= stats["peak_zone_x"] <= 105
    assert 0 <= stats["peak_zone_y"] <= 68


def test_scenario_7_scope_violations():
    with pytest.raises(ValueError, match="partido"):
        lpf.analytics.analyze_passes(equipo="river-plate")

    with pytest.raises(TypeError):
        lpf.analytics.fit_xg_model(equipo="racing")  # type: ignore[call-arg]


def test_scenario_8_radar_metrics():
    stats = lpf.analytics.analyze_radar(
        torneo=TORNEO_2026,
        anio=ANIO,
        equipo="river-plate",
    )
    assert "river-plate" in stats["metrics"]
    assert len(stats["metric_names"]) == 8
    assert all(
        isinstance(value, (int, float))
        for team_metrics in stats["metrics"].values()
        for value in team_metrics.values()
    )


def test_scenario_10_translation_smoke(real_data_root: Path):
    events_file = _events_file(real_data_root)
    if not events_file.is_file():
        pytest.skip(f"expected event file missing: {events_file}")
    raw = json.loads(events_file.read_text(encoding="utf-8"))
    translator = OptaTranslator()
    canonical_events = [translator.translate(event) for event in raw["events"]]

    assert all(isinstance(event.type_name, str) for event in canonical_events)
    assert all(0 <= event.x <= 105 for event in canonical_events)
    assert all(0 <= event.y <= 68 for event in canonical_events)

    passes = [event for event in canonical_events if event.type_name == "pass"]
    shots = [event for event in canonical_events if event.type_name == "shot"]
    assert len(passes) > 0
    assert len(shots) > 0

    unknown = sum(1 for event in canonical_events if event.type_name == "unknown")
    assert unknown / len(canonical_events) < 0.05
