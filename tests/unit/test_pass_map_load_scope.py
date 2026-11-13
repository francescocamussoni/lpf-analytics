"""US1 load scope: pass map resolves one canonical fixture without fecha."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics import plot_pass_map_player, plot_pass_network
from lpf.analytics.viz.style import format_fixture_line, jornada_label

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


def _figure_text(figure: object) -> str:
    chunks: list[str] = []
    for artist in figure.findobj(lambda obj: hasattr(obj, "get_text")):  # type: ignore[attr-defined]
        try:
            text = artist.get_text()
        except TypeError:
            continue
        if text:
            chunks.append(str(text))
    return "\n".join(chunks)


def _xi(prefix: str) -> str:
    return ", ".join(f"{prefix}{index:02d}" for index in range(1, 12))


def _both_perspectives(data_root: Path) -> None:
    """Same match under both club directories. Sorted order keeps away-fc first."""
    home_xi = _xi("h")
    away_xi = _xi("a")
    payload = {
        "source_match_id": "both_perspectives",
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
                "qualifiers": [{"id": 1, "qualifierId": 30, "value": home_xi}],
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
                "qualifiers": [{"id": 2, "qualifierId": 30, "value": away_xi}],
            },
            _pass("open-complete", 2, outcome=1, end_x="70.0", end_y="45.0"),
        ],
    }
    for equipo, rival in (("away-fc", "home-fc"), ("home-fc", "away-fc")):
        path = (
            data_root
            / "events"
            / "2026"
            / "apertura"
            / equipo
            / rival
            / "fecha-01"
            / "both_perspectives.events.json"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")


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


def test_both_perspectives_draw_the_requested_club(tmp_path: Path) -> None:
    data_root = tmp_path / "data"
    (data_root / "events").mkdir(parents=True)
    _both_perspectives(data_root)
    lpf.analytics.configure(data_root=data_root)

    requested = format_fixture_line("Home FC", "Away FC", jornada_label("fecha-01"))
    indexed_first = format_fixture_line("Away FC", "Home FC", jornada_label("fecha-01"))
    figures = []
    try:
        passes = plot_pass_map_player(
            "home-fc",
            anio=2026,
            torneo="apertura",
            rival="away-fc",
            jugador="Test Player",
        )
        network = plot_pass_network(
            "home-fc",
            anio=2026,
            torneo="apertura",
            rival="away-fc",
        )
        figures = [passes["figure"], network["figure"]]
        assert passes["total_passes"] > 0
        for figure in figures:
            text = _figure_text(figure)
            assert requested in text
            assert indexed_first not in text
    finally:
        for figure in figures:
            if figure is not None:
                plt.close(figure)
