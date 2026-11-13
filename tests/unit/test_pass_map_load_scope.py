"""US1 load scope: pass map resolves one canonical fixture without fecha."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics import plot_pass_map_player

_MATCH_ID = "pm_complete"


def _pass(event_id: str, seq: int, *, outcome: int, end_x: str, end_y: str) -> dict:
    return {
        "event_id": event_id,
        "seq": seq,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_id": 1,
        "type_name": None,
        "team_id": "team-home-fc",
        "player_id": "Test Player",
        "x": 40.0,
        "y": 50.0,
        "qualifiers": [
            {"id": 1, "qualifierId": 140, "value": end_x},
            {"id": 2, "qualifierId": 141, "value": end_y},
        ],
        "raw": {"outcome": outcome},
    }


def _write_canonical_fixture(data_root: Path) -> Path:
    payload = {
        "source_match_id": _MATCH_ID,
        "anio": "2026",
        "torneo": "apertura",
        "jornada": "fecha-01",
        "kickoff_date": "2026-06-10",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "coverage": "complete",
        "events": [
            {
                "event_id": "setup-home",
                "seq": 0,
                "period": 16,
                "minute": 0,
                "second": 0,
                "type_id": 34,
                "team_id": "team-home-fc",
                "player_id": None,
                "x": 0.0,
                "y": 0.0,
                "qualifiers": [],
            },
            {
                "event_id": "setup-away",
                "seq": 1,
                "period": 16,
                "minute": 0,
                "second": 1,
                "type_id": 34,
                "team_id": "team-away-fc",
                "player_id": None,
                "x": 0.0,
                "y": 0.0,
                "qualifiers": [],
            },
            _pass("open-complete", 2, outcome=1, end_x="70.0", end_y="45.0"),
        ],
    }
    path = (
        data_root
        / "events"
        / "2026"
        / "apertura"
        / "home-fc"
        / "away-fc"
        / "fecha-01"
        / f"{_MATCH_ID}.events.json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_pass_map_player_resolves_the_only_regular_jornada(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_root = tmp_path / "data"
    (data_root / "events").mkdir(parents=True)
    fixture = _write_canonical_fixture(data_root)
    lpf.analytics.configure(data_root=data_root)

    original_read = Path.read_text
    events_reads: list[Path] = []

    def spy_read(self: Path, *args: object, **kwargs: object) -> str:
        text = original_read(self, *args, **kwargs)
        resolved = self.resolve()
        if resolved.name.endswith(".events.json"):
            events_reads.append(resolved)
        return text

    monkeypatch.setattr(Path, "read_text", spy_read)

    result = plot_pass_map_player(
        "home-fc",
        anio=2026,
        torneo="apertura",
        rival="away-fc",
        jugador="Test Player",
    )
    try:
        unique = {path for path in events_reads}
        assert unique == {fixture.resolve()}
        assert fixture.name == f"{_MATCH_ID}.events.json"
        assert result["jugador_id"] == "Test Player"
    finally:
        figure = result.get("figure")
        if figure is not None:
            plt.close(figure)
