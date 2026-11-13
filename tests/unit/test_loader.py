"""Unit tests for DataLoader."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.config import get_data_root_path
from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.team_registry import TeamRegistry
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.core.coverage import Coverage
from lpf.core.paths import events_dir


_YEAR_LAYOUT_TESTS = frozenset(
    {
        "test_resolve_unique_regular_without_fecha",
        "test_two_regular_jornadas_require_fecha",
        "test_no_regular_lists_rounds",
        "test_anio_includes_both_tournaments_and_playoffs",
        "test_torneo_without_anio_raises",
    }
)


@pytest.fixture(autouse=True)
def setup_loader(fixture_data_root: Path, request: pytest.FixtureRequest):
    # Year-layout tests pin LPF_DATA_ROOT themselves. configure() would hide it.
    if request.node.name not in _YEAR_LAYOUT_TESTS:
        lpf.analytics.configure(data_root=fixture_data_root)
    loader = DataLoader.get_instance()
    loader.clear_cache()
    TeamRegistry.get_instance().clear_cache()
    yield
    loader.clear_cache()
    TeamRegistry.get_instance().clear_cache()


def test_load_match_returns_canonical_events(sample_events_file: Path):
    loader = DataLoader.get_instance()
    events = loader.load_match_file(sample_events_file)
    assert len(events) > 0
    assert all(isinstance(e, CanonicalEvent) for e in events)
    assert any(e.type_name == "pass" for e in events)


def test_cache_hit_on_second_load():
    loader = DataLoader.get_instance()
    events1 = loader.load_match(
        "2026", "apertura", "home-team", "away-team", "fecha-01", "test_match_001"
    )
    events2 = loader.load_match(
        "2026", "apertura", "home-team", "away-team", "fecha-01", "test_match_001"
    )
    assert events1 is events2


def test_find_matches_filters_by_team():
    loader = DataLoader.get_instance()
    matches = loader.find_matches(team="home-team")
    assert len(matches) >= 1
    assert all("home-team" in m.teams for m in matches)


def test_find_matches_deduplicates_team_perspective_copies():
    """``test_match_001`` is stored under both team perspectives on disk."""
    loader = DataLoader.get_instance()
    match_ids = [
        m.match_id
        for m in loader.find_matches(anio="2026", torneo="apertura", team="home-team")
    ]
    assert sorted(match_ids) == ["test_match_001", "test_match_002"]


def test_events_are_not_double_counted_across_perspectives():
    loader = DataLoader.get_instance()
    own, _rival, _scope = loader.load_events_with_rival(
        "home-team", torneo="apertura", anio="2026"
    )

    events_root = events_dir(get_data_root_path()) / "2026" / "apertura"
    expected = sum(
        1
        for relpath in (
            "home-team/away-team/fecha-01/test_match_001.events.json",
            "home-team/away-team/fecha-01/test_match_002.events.json",
        )
        for event in loader.load_match_file(events_root / relpath)
        if event.team_id == "team-home-001"
    )

    assert expected > 0
    assert len(own) == expected
    assert [e for e in own if e.team_id != "team-home-001"] == []


def test_team_id_resolution_is_not_based_on_setup_order():
    """Both sides must resolve to their own squad's contestantId."""
    loader = DataLoader.get_instance()
    meta = next(
        m
        for m in loader.find_matches(anio="2026", torneo="apertura", team="home-team")
        if m.match_id == "test_match_001"
    )
    assert loader.team_id_for_match(meta, "home-team") == "team-home-001"
    assert loader.team_id_for_match(meta, "away-team") == "team-away-001"


def test_venue_slugs_from_match_payload():
    loader = DataLoader.get_instance()
    meta = next(
        m
        for m in loader.find_matches(anio="2026", torneo="apertura", team="home-team")
        if m.match_id == "test_match_001"
    )
    assert loader.venue_slugs(meta) == ("home-team", "away-team")


def test_list_torneos():
    loader = DataLoader.get_instance()
    torneos = loader.list_torneos()
    assert "2026" in torneos
    assert loader.require_torneo("apertura") == ["2026"]


def test_summarize_coverage_reads_the_year_tree():
    summary = DataLoader.get_instance().summarize_coverage(
        anio="2026", torneo="apertura", equipo="home-team"
    )
    assert summary.total >= 1


def test_match_meta_reads_coverage_from_delivery_document():
    loader = DataLoader.get_instance()
    existing = next(
        m
        for m in loader.find_matches(anio="2026", torneo="apertura", team="home-team")
        if m.match_id == "test_match_001"
    )
    assert existing.coverage is Coverage.complete
    assert existing.coverage_reason is None

    by_id = {
        m.match_id: m
        for m in loader.find_matches(anio="2026", torneo="apertura", team="alpha-fc")
    }
    assert set(by_id) == {
        "cov_complete",
        "cov_partial",
        "cov_missing",
        "cov_no_field",
    }
    assert by_id["cov_complete"].coverage is Coverage.complete
    assert by_id["cov_complete"].coverage_reason is None
    assert by_id["cov_partial"].coverage is Coverage.partial
    assert by_id["cov_partial"].coverage_reason == "Periodo 2 ausente"
    assert by_id["cov_missing"].coverage is Coverage.missing
    assert by_id["cov_missing"].coverage_reason == "No se obtuvo serie de eventos"
    assert by_id["cov_no_field"].coverage is Coverage.unknown
    assert by_id["cov_no_field"].coverage_reason is None


def test_match_meta_unreadable_document_is_unknown(tmp_path: Path):
    root = tmp_path / "data"
    path = (
        root
        / "events"
        / "2026"
        / "apertura"
        / "alpha-fc"
        / "beta-fc"
        / "fecha-01"
        / "broken.events.json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not-json", encoding="utf-8")
    lpf.analytics.configure(data_root=root)

    matches = DataLoader.get_instance().find_matches()
    assert len(matches) == 1
    assert matches[0].coverage is Coverage.unknown
    assert matches[0].coverage_reason is None


def test_find_matches_fixture_does_not_scan_tournament(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = DataLoader.get_instance()
    loader.clear_cache()
    original = Path.rglob
    roots: list[Path] = []

    def wrapped(self: Path, pattern: str):
        if pattern == "*.events.json":
            roots.append(self)
        yield from original(self, pattern)

    monkeypatch.setattr(Path, "rglob", wrapped)
    matches = loader.find_matches(
        anio="2026",
        torneo="apertura",
        team="home-team",
        rival="away-team",
        jornada="fecha-01",
    )
    assert {match.match_id for match in matches} == {"test_match_001", "test_match_002"}
    assert roots
    assert all(path.name == "2026" for path in roots)


def test_find_matches_team_season_does_not_scan_other_teams(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = DataLoader.get_instance()
    loader.clear_cache()
    original = Path.rglob
    roots: list[Path] = []

    def wrapped(self: Path, pattern: str):
        if pattern == "*.events.json":
            roots.append(self)
        yield from original(self, pattern)

    monkeypatch.setattr(Path, "rglob", wrapped)
    matches = loader.find_matches(anio="2026", torneo="apertura", team="home-team")
    assert matches
    assert roots
    assert all(path.name == "2026" for path in roots)


def test_list_teams_does_not_rglob_event_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = DataLoader.get_instance()
    loader.clear_cache()
    original = Path.rglob

    def wrapped(self: Path, pattern: str):
        if pattern == "*.events.json":
            raise AssertionError("list_teams must not parse the events tree")
        yield from original(self, pattern)

    monkeypatch.setattr(Path, "rglob", wrapped)
    teams = loader.list_teams(anio="2026", torneo="apertura")
    assert "home-team" in teams
    assert "away-team" in teams


def test_resolve_match_does_not_rglob_all_event_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = DataLoader.get_instance()
    loader.clear_cache()
    original = Path.rglob

    def wrapped(self: Path, pattern: str):
        if pattern == "*.events.json":
            raise AssertionError("match resolve must not scan every events.json")
        yield from original(self, pattern)

    monkeypatch.setattr(Path, "rglob", wrapped)
    meta = loader.resolve_match_for_equipo(
        "home-team", "test_match_001", torneo="apertura", anio="2026"
    )
    assert meta.match_id == "test_match_001"


def test_match_scope_does_not_rglob_all_event_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = DataLoader.get_instance()
    loader.clear_cache()
    original = Path.rglob

    def wrapped(self: Path, pattern: str):
        if pattern == "*.events.json":
            raise AssertionError("match scope must not scan every events.json")
        yield from original(self, pattern)

    monkeypatch.setattr(Path, "rglob", wrapped)
    own, rival, scope = loader.load_events_with_rival(
        "home-team", torneo="apertura", partido="test_match_001", anio="2026"
    )
    assert scope == "match"
    assert own
    summary = loader.summarize_coverage(
        anio="2026",
        equipo="home-team",
        torneo="apertura",
        partido="test_match_001",
    )
    assert summary.total == 1
    loader.resolve_match_for_equipo(
        "home-team", "test_match_001", torneo="apertura", anio="2026"
    )


def _write(root: Path, anio, torneo, equipo, rival, jornada, match_id, kickoff):
    path = root / "events" / anio / torneo / equipo / rival / jornada / f"{match_id}.events.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "anio": anio,
                "torneo": torneo,
                "jornada": jornada,
                "kickoff_date": kickoff,
                "source_match_id": match_id,
                "coverage": "complete",
                "events": [],
            }
        ),
        encoding="utf-8",
    )


def test_resolve_unique_regular_without_fecha(tmp_path, monkeypatch):
    _write(
        tmp_path,
        "2025",
        "apertura",
        "san-lorenzo",
        "deportivo-riestra",
        "fecha-14",
        "abc",
        "2025-04-20",
    )
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    meta = DataLoader.get_instance().resolve_fixture(
        anio="2025", torneo="apertura", equipo="san-lorenzo", rival="deportivo-riestra"
    )
    assert meta.jornada == "fecha-14"
    assert meta.match_id == "abc"


def test_two_regular_jornadas_require_fecha(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "aa", "bb", "fecha-01", "m1", "2025-02-01")
    _write(tmp_path, "2025", "apertura", "aa", "bb", "fecha-02", "m2", "2025-02-08")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    with pytest.raises(data_root_error) as exc:
        DataLoader.get_instance().resolve_fixture(
            anio="2025", torneo="apertura", equipo="aa", rival="bb"
        )
    assert "fecha" in str(exc.value)


def test_no_regular_lists_rounds(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "aa", "bb", "octavos", "m1", "2025-05-10")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    with pytest.raises(data_root_error) as exc:
        DataLoader.get_instance().resolve_fixture(
            anio="2025", torneo="apertura", equipo="aa", rival="bb"
        )
    assert "octavos" in str(exc.value)


def test_anio_includes_both_tournaments_and_playoffs(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "aa", "bb", "fecha-01", "m1", "2025-02-01")
    _write(tmp_path, "2025", "clausura", "aa", "bb", "octavos", "m2", "2025-12-01")
    _write(tmp_path, "2026", "apertura", "aa", "bb", "fecha-01", "m3", "2026-02-01")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    matches = DataLoader.get_instance().find_matches(anio="2025")
    assert {m.match_id for m in matches} == {"m1", "m2"}


def test_torneo_without_anio_raises():
    with pytest.raises(ValueError, match="torneo requiere anio"):
        DataLoader.get_instance().find_matches(torneo="apertura")
