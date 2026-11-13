from pathlib import Path

from lpf.core.paths import canonical_events_path, is_year_layout


def test_events_path_uses_year_tournament_and_jornada(tmp_path: Path):
    path = canonical_events_path(
        tmp_path, "2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc"
    )
    assert path == (
        tmp_path / "events" / "2025" / "apertura" / "san-lorenzo"
        / "deportivo-riestra" / "fecha-14" / "abc.events.json"
    )


def test_year_layout_is_six_segments():
    assert is_year_layout(
        ("2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc.events.json")
    )
    assert is_year_layout(
        ("2025", "clausura", "estudiantes", "racing-club", "final", "abc.events.json")
    )
    assert not is_year_layout(
        ("liga-profesional-argentina-2025", "san-lorenzo", "riestra", "2025-04-20", "abc.events.json")
    )
