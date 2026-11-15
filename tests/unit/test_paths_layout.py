from pathlib import Path

from lpf.core.paths import (
    canonical_events_path,
    is_year_layout,
    legacy_crest_file,
    legacy_events_path,
    legacy_players_file,
    resolve_events_path,
    resolve_players_file,
)


def test_events_path_uses_year_tournament_and_jornada(tmp_path: Path):
    path = canonical_events_path(
        tmp_path, "2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc"
    )
    assert path == (
        tmp_path / "2025" / "events" / "apertura" / "san-lorenzo"
        / "deportivo-riestra" / "fecha-14" / "abc.events.json"
    )


def test_year_layout_is_five_segments_under_the_year_folder():
    assert is_year_layout(
        ("apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc.events.json")
    )
    assert is_year_layout(
        ("2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc.events.json")
    )
    assert is_year_layout(
        ("2025", "clausura", "estudiantes", "racing-club", "final", "abc.events.json")
    )
    assert not is_year_layout(
        ("liga-profesional-argentina-2025", "san-lorenzo", "riestra", "2025-04-20", "abc.events.json")
    )


def test_readers_fall_back_to_the_previous_tree(tmp_path: Path):
    legacy_events = legacy_events_path(
        tmp_path, "2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc"
    )
    legacy_events.parent.mkdir(parents=True)
    legacy_events.write_text("{}", encoding="utf-8")
    assert resolve_events_path(
        tmp_path, "2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc"
    ) == legacy_events

    plantel = legacy_players_file(tmp_path, 2025)
    plantel.parent.mkdir(parents=True)
    plantel.write_text("{}", encoding="utf-8")
    assert resolve_players_file(tmp_path, 2025) == plantel

    crest = legacy_crest_file(tmp_path, "san-lorenzo")
    crest.parent.mkdir(parents=True)
    crest.write_bytes(b"png")
    from lpf.analytics.viz.crests import crest_path_for_slug

    assert crest_path_for_slug("san-lorenzo", tmp_path, anio=2025) == crest
