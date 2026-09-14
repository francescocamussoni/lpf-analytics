"""T015 — files written by scrape squads persist are readable by PlayerRegistry."""

from __future__ import annotations

from pathlib import Path

import lpf.analytics
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.scraping.store.players_layout import persist_squads_year

_PAYLOAD = {
    "squad": [
        {
            "contestantId": "contestant-gimnasia-mendoza",
            "contestantName": "CA Gimnasia y Esgrima de Mendoza",
            "person": [
                {
                    "id": "player-modica",
                    "firstName": "Agustin",
                    "lastName": "Modica",
                    "matchName": "A. Modica",
                    "shirtNumber": 9,
                }
            ],
        }
    ]
}


def test_persisted_squads_file_loads_in_player_registry(tmp_path: Path) -> None:
    persist_squads_year(tmp_path, 2026, _PAYLOAD)
    lpf.analytics.configure(data_root=tmp_path)
    PlayerRegistry._instance = None
    registry = PlayerRegistry.get_instance()
    registry.load(2026)
    assert registry.get_name("player-modica", year=2026) == "A. Modica"
