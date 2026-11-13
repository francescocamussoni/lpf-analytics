"""US1 load scope: pass heatmap reads one canonical ``*.events.json``."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics import plot_pass_heatmap

_MATCH_ID = "ph_complete"


def _source() -> Path:
    matches = list(Path(__file__).resolve().parents[1].rglob(f"{_MATCH_ID}.events.json"))
    assert len(matches) == 1
    return matches[0]


def test_pass_heatmap_fixture_reads_only_the_requested_match(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_root = tmp_path / "data"
    fixture = (
        data_root
        / "events"
        / "2026"
        / "apertura"
        / "home-fc"
        / "away-fc"
        / "fecha-01"
        / f"{_MATCH_ID}.events.json"
    )
    fixture.parent.mkdir(parents=True)
    payload = json.loads(_source().read_text(encoding="utf-8"))
    payload["anio"] = "2026"
    payload["torneo"] = "apertura"
    payload["jornada"] = "fecha-01"
    fixture.write_text(json.dumps(payload), encoding="utf-8")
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

    result = plot_pass_heatmap(
        "home-fc",
        anio=2026,
        torneo="apertura",
        rival="away-fc",
    )
    try:
        assert {path.resolve() for path in events_reads} == {fixture.resolve()}
        assert fixture.name == f"{_MATCH_ID}.events.json"
    finally:
        figure = result.get("figure")
        if figure is not None:
            plt.close(figure)
