"""US1 load scope: pass map reads a single ``*.events.json`` (T011)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.viz.pass_map import PassMap


@pytest.fixture(autouse=True)
def _configure_fixtures(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def test_pass_map_player_reads_only_the_requested_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_read = Path.read_text
    events_reads: list[Path] = []

    def spy_read(self: Path, *args: object, **kwargs: object) -> str:
        text = original_read(self, *args, **kwargs)
        resolved = self.resolve()
        if resolved.name.endswith(".events.json"):
            events_reads.append(resolved)
        return text

    find_calls: list[dict[str, str | None]] = []
    original_find = DataLoader.find_matches

    def spy_find(
        self: DataLoader,
        season_slug: str | None = None,
        team: str | None = None,
        *,
        rival: str | None = None,
        kickoff_date: str | None = None,
    ) -> list:
        find_calls.append(
            {
                "season_slug": season_slug,
                "team": team,
                "rival": rival,
                "kickoff_date": kickoff_date,
            }
        )
        return original_find(
            self,
            season_slug,
            team,
            rival=rival,
            kickoff_date=kickoff_date,
        )

    monkeypatch.setattr(Path, "read_text", spy_read)
    monkeypatch.setattr(DataLoader, "find_matches", spy_find)

    result = PassMap().player(
        torneo="pass-map-torneo",
        equipo="home-fc",
        rival="away-fc",
        fecha="2026-06-10",
        jugador="player-pass-map-001",
    )
    try:
        unique = {path for path in events_reads}
        assert len(unique) == 1
        only = next(iter(unique))
        assert only.name == "pm_complete.events.json"
        assert "pass-map-torneo" in only.parts
        assert "pm_partial.events.json" not in {path.name for path in unique}
        assert "shot-map-torneo" not in only.parts
        assert "test-torneo" not in only.parts

        assert find_calls
        scoped = find_calls[0]
        assert scoped["season_slug"] == "pass-map-torneo"
        assert scoped["team"] == "home-fc"
        assert scoped["rival"] == "away-fc"
        assert scoped["kickoff_date"] == "2026-06-10"
    finally:
        figure = result.get("figure")
        if figure is not None:
            plt.close(figure)
