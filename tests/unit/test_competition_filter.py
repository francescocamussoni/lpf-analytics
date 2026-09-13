"""Unit tests for competition allow/deny filtering."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.scraping.discover.browser import parse_jsonp
from lpf.scraping.discover.competitions import (
    competition_allowed,
    is_argentina_match_feed,
    is_extra_denied_slug,
    parse_competition_path,
    parse_competition_url,
)
from lpf.scraping.discover.fixtures import match_record_from_feed
from lpf.scraping.settings import CompetitionRules, build_settings

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "discover" / "rc_match.json"


@pytest.fixture
def rules(tmp_path: Path) -> CompetitionRules:
    return build_settings(data_dir=tmp_path).load_competition_rules()


def test_copa_argentina_rejected(rules: CompetitionRules) -> None:
    assert not competition_allowed(
        slug="copa-argentina-2026",
        display_name="Copa Argentina 2026",
        rules=rules,
    )


def test_primera_nacional_rejected(rules: CompetitionRules) -> None:
    assert not competition_allowed(
        slug="primera-nacional-2026",
        display_name="Primera Nacional 2026",
        rules=rules,
    )


def test_primera_b_rejected(rules: CompetitionRules) -> None:
    assert not competition_allowed(
        slug="primera-b-2026",
        display_name="Primera B 2026",
        rules=rules,
    )


def test_primera_a_without_argentina_rejected(rules: CompetitionRules) -> None:
    assert not competition_allowed(
        slug="primera-a-2026",
        display_name="Primera A 2026",
        rules=rules,
    )


def test_liga_profesional_argentina_allowed(rules: CompetitionRules) -> None:
    assert competition_allowed(
        slug="liga-profesional-argentina-2026",
        display_name="Liga Profesional Argentina 2026",
        rules=rules,
    )


def test_spanish_primera_division_not_argentina_slug(rules: CompetitionRules) -> None:
    assert not competition_allowed(
        slug="primera-división-2026-2027",
        display_name="Primera División 2026/2027",
        rules=rules,
    )


def test_youth_league_extra_deny() -> None:
    assert is_extra_denied_slug("superliga-u19-2026-2027")


def test_parse_competition_url() -> None:
    url = (
        "https://www.scoresway.com/en_GB/soccer/liga-profesional-argentina-2026/"
        "8v84l9nq3d5t0j4gb781i3llg/fixtures"
    )
    assert parse_competition_url(url) == (
        "liga-profesional-argentina-2026",
        "8v84l9nq3d5t0j4gb781i3llg",
    )


def test_match_record_from_fixture() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert is_argentina_match_feed(payload)
    record = match_record_from_feed(
        payload,
        season_slug="liga-profesional-argentina-2026",
    )
    assert record is not None
    assert record.home_team == "Rosario Central"
    assert record.opponent == "Estudiantes Río Cuarto"
    assert record.venue_role == "home"
    assert record.kickoff_date == "2026-11-08"
    assert "match/view/33u2twrum3385yyg9hdodv4lw" in record.match_url


def test_parse_competition_path_results() -> None:
    parsed = parse_competition_path(
        "/en_GB/soccer/liga-profesional-argentina-2025/3l4bzc8syz1ea2dnv453kp89g/results"
    )
    assert parsed == (
        "liga-profesional-argentina-2025",
        "3l4bzc8syz1ea2dnv453kp89g",
    )


def test_match_record_includes_knockout_stage() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload["matchInfo"]["stage"] = {"name": "Apertura - Quarter-finals"}
    record = match_record_from_feed(payload, season_slug="liga-profesional-argentina-2026")
    assert record is not None
    assert record.home_team == "Rosario Central"


def test_parse_jsonp_wrapper() -> None:
    payload = parse_jsonp('cb123({"match":[]})')
    assert payload == {"match": []}
