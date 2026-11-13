"""Official scores on the delivery document (T013)."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.scraping.domain.stage import MatchPlacement
from lpf.scraping.normalize.events import (
    backfill_events_official_scores,
    build_delivery_document,
    patch_delivery_official_scores,
    resolve_official_scores,
)

_SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "matchevent" / "sample_match.json"
_MATCH_URL = "https://example.com/match/scores"


def _payload(*, scores: dict | None = None, extra_live: dict | None = None) -> dict:
    live: dict = {"event": []}
    details: dict = {}
    if scores is not None:
        details["scores"] = scores
    if extra_live:
        live.update(extra_live)
    if details:
        live["matchDetails"] = details
    return {
        "matchInfo": {
            "id": "score-match",
            "contestant": [
                {"id": "h", "name": "Home", "position": "home"},
                {"id": "a", "name": "Away", "position": "away"},
            ],
            "competition": {"id": "c"},
        },
        "liveData": live,
    }


def _document(
    payload: dict,
    *,
    score_home: int | None = None,
    score_away: int | None = None,
) -> dict:
    return build_delivery_document(
        payload,
        match_url=_MATCH_URL,
        season_slug="example-torneo",
        kickoff_date="2026-04-10",
        source_match_id="score-match",
        placement=MatchPlacement("2026", "apertura", "fecha-01"),
        stage_name="1st Phase",
        week="1",
        score_home=score_home,
        score_away=score_away,
    )


def test_total_scores_are_persisted() -> None:
    doc = _document(_payload(scores={"total": {"home": 2, "away": 1}}))
    assert doc["score_home"] == 2
    assert doc["score_away"] == 1


def test_ft_scores_used_when_total_missing() -> None:
    doc = _document(_payload(scores={"ft": {"home": 0, "away": 3}}))
    assert doc["score_home"] == 0
    assert doc["score_away"] == 3


def test_missing_scores_persist_as_none() -> None:
    doc = _document(_payload())
    assert doc["score_home"] is None
    assert doc["score_away"] is None


def test_one_side_missing_still_writes_both_fields() -> None:
    doc = _document(_payload(scores={"total": {"home": 2}}))
    assert "score_home" in doc
    assert "score_away" in doc
    assert doc["score_home"] == 2
    assert doc["score_away"] is None


def test_catalog_like_keys_are_ignored() -> None:
    payload = _payload(scores={"total": {"home": 1, "away": 0}})
    payload["catalog"] = {"score_home": 9, "score_away": 9}
    payload["score_home"] = 8
    payload["score_away"] = 8
    doc = _document(payload)
    assert doc["score_home"] == 1
    assert doc["score_away"] == 0


def test_sample_match_fixture_has_no_feed_scores() -> None:
    payload = json.loads(_SAMPLE.read_text(encoding="utf-8"))
    doc = _document(payload)
    assert doc["score_home"] is None
    assert doc["score_away"] is None


def test_catalog_pair_fills_when_feed_has_no_scores() -> None:
    doc = _document(_payload(), score_home=2, score_away=1)
    assert doc["score_home"] == 2
    assert doc["score_away"] == 1


def test_feed_pair_wins_over_catalog() -> None:
    doc = _document(
        _payload(scores={"total": {"home": 1, "away": 0}}),
        score_home=9,
        score_away=9,
    )
    assert doc["score_home"] == 1
    assert doc["score_away"] == 0


def test_incomplete_catalog_does_not_replace_partial_feed() -> None:
    assert resolve_official_scores(2, None, 2, 1) == (2, 1)
    assert resolve_official_scores(2, None, 2, None) == (2, None)


def test_zero_zero_is_a_valid_official_score() -> None:
    assert resolve_official_scores(None, None, 0, 0) == (0, 0)


def test_patch_and_backfill_write_official_scores(tmp_path: Path) -> None:
    events_dir = tmp_path / "events"
    path = events_dir / "torneo" / "home" / "away" / "2026-01-01" / "match-1.events.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"source_match_id": "match-1", "events": []}),
        encoding="utf-8",
    )
    assert patch_delivery_official_scores(path, 3, 0) is True
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["score_home"] == 3
    assert payload["score_away"] == 0
    assert patch_delivery_official_scores(path, 3, 0) is False
    path.write_text(
        '{\n  "source_match_id": "match-1",\n  "kickoff_date": "2026-01-01",\n  "events": []\n}\n',
        encoding="utf-8",
    )
    assert patch_delivery_official_scores(path, 1, 1) is True
    assert json.loads(path.read_text(encoding="utf-8"))["score_away"] == 1
    assert backfill_events_official_scores(events_dir, {"match-1": (1, 1)}) == 0
    other = events_dir / "torneo" / "home" / "away" / "2026-01-02" / "match-2.events.json"
    other.parent.mkdir(parents=True)
    other.write_text(
        '{\n  "source_match_id": "match-2",\n  "kickoff_date": "2026-01-02",\n  "events": []\n}\n',
        encoding="utf-8",
    )
    assert backfill_events_official_scores(events_dir, {"match-2": (4, 2)}) == 1
    assert json.loads(other.read_text(encoding="utf-8"))["score_home"] == 4
