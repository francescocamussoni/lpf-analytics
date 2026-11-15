"""T009 — JSONP wrap, atomic persist, and no-overwrite on failed squads years.

Imports ``lpf.scraping.store.players_layout`` (implemented in T011).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from lpf.core.paths import players_file
from lpf.scraping.store.players_layout import persist_squads_year, wrap_squads_jsonp

_JSONP = re.compile(r"^W[0-9a-f]+\((.+)\)$", re.DOTALL)

_PAYLOAD = {
    "squad": [
        {
            "contestantId": "team-1",
            "contestantName": "Alpha FC",
            "person": [{"id": "p1", "matchName": "A. One", "lastName": "One"}],
        }
    ]
}


def test_wrap_squads_jsonp_matches_player_registry_envelope() -> None:
    wrapped = wrap_squads_jsonp(_PAYLOAD)
    match = _JSONP.match(wrapped.strip())
    assert match is not None
    inner = json.loads(match.group(1))
    assert inner["squad"][0]["contestantId"] == "team-1"


def test_persist_writes_jsonp_delivery(tmp_path: Path) -> None:
    status = persist_squads_year(tmp_path, 2026, _PAYLOAD)
    assert status == "written"
    delivery = players_file(tmp_path, 2026)
    assert delivery.is_file()
    text = delivery.read_text(encoding="utf-8")
    match = _JSONP.match(text.strip())
    assert match is not None
    inner = json.loads(match.group(1))
    assert inner["squad"][0]["contestantId"] == "team-1"
    assert not (tmp_path / "raw").exists()


def test_persist_replaces_previous_file_on_success(tmp_path: Path) -> None:
    persist_squads_year(tmp_path, 2026, _PAYLOAD)
    updated = {
        "squad": [
            {
                "contestantId": "team-2",
                "person": [{"id": "p2", "matchName": "B. Two"}],
            }
        ]
    }
    persist_squads_year(tmp_path, 2026, updated)
    text = players_file(tmp_path, 2026).read_text(encoding="utf-8")
    inner = json.loads(_JSONP.match(text.strip()).group(1))
    assert inner["squad"][0]["contestantId"] == "team-2"


def test_persist_does_not_overwrite_on_failed_payload(tmp_path: Path) -> None:
    persist_squads_year(tmp_path, 2026, _PAYLOAD)
    before = players_file(tmp_path, 2026).read_bytes()
    status = persist_squads_year(tmp_path, 2026, None)
    assert status == "failed"
    assert players_file(tmp_path, 2026).read_bytes() == before


def test_persist_failed_without_prior_file_creates_nothing(tmp_path: Path) -> None:
    status = persist_squads_year(tmp_path, 2025, None)
    assert status == "failed"
    assert not players_file(tmp_path, 2025).exists()
    assert not (tmp_path / "raw" / "squads" / "players_2025.json").exists()


def test_persist_squads_does_not_write_raw(tmp_path: Path):
    payload = {"squad": [{"contestantId": "abc", "person": [{"id": "1", "type": "player"}]}]}
    status = persist_squads_year(tmp_path, 2025, payload)
    assert status == "written"
    assert players_file(tmp_path, 2025).is_file()
    assert not (tmp_path / "players" / "players_2025.json").exists()
    assert not (tmp_path / "raw").exists()
