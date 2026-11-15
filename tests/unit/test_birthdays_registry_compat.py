"""T014 — enriched plantel JSONP still loads in PlayerRegistry."""

from __future__ import annotations

import json
from pathlib import Path

import lpf.analytics
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.core.paths import players_file
from lpf.scraping.store.players_layout import (
    parse_squads_payload,
    persist_birthdays_year,
    persist_squads_year,
)

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "squads"


def test_enriched_jsonp_loads_match_name(tmp_path: Path) -> None:
    plantel = parse_squads_payload(
        (_FIXTURES / "players_no_dob.jsonp").read_text(encoding="utf-8")
    )
    persist_squads_year(tmp_path, 2025, plantel)
    status = persist_birthdays_year(
        tmp_path,
        2025,
        plantel,
        {"player-loan": "2001-04-12", "player-only-alpha": "1998-11-03"},
    )
    assert status == "written"
    text = players_file(tmp_path, 2025).read_text(encoding="utf-8")
    assert "dateOfBirth" in text
    assert '"age"' not in text

    lpf.analytics.configure(data_root=tmp_path)
    PlayerRegistry._instance = None
    registry = PlayerRegistry.get_instance()
    registry.load(2025)
    assert registry.get_name("player-loan", year=2025) == "L. Dual"
    assert registry.get_name("player-only-alpha", year=2025) == "A. Only"
    inner = json.loads(text[text.index("(") + 1 : text.rindex(")")])
    assert inner["squad"][0]["person"][0]["id"] == "player-loan"
