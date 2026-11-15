"""Tests for the canonical storage layout helpers in ``lpf.core.paths``.

Covers construction and recognition of all three layouts documented in
data-model.md §Layout canónico and research.md R4.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lpf.core.paths import (
    catalog_path,
    crest_file,
    crests_dir,
    events_dir,
    events_path,
    is_canonical_layout,
    is_legacy_date_layout,
    is_perspective_without_date,
    logs_dir,
    players_dir,
    players_file,
    raw_dir,
    raw_path,
    reports_dir,
)

# Shared test data
_TORNEO   = "liga-profesional-argentina-2026"
_TEAM     = "rosario-central"
_RIVAL    = "boca-juniors"
_FECHA    = "2026-03-15"
_MATCH_ID = "abc123xyz"


# ---------------------------------------------------------------------------
# Top-level directory helpers
# ---------------------------------------------------------------------------

class TestTopLevelDirectories:
    def test_events_dir(self, tmp_path: Path) -> None:
        assert events_dir(tmp_path) == tmp_path / "events"

    def test_raw_dir(self, tmp_path: Path) -> None:
        assert raw_dir(tmp_path) == tmp_path / "raw"

    def test_players_dir(self, tmp_path: Path) -> None:
        assert players_dir(tmp_path) == tmp_path / "players"

    def test_crests_dir(self, tmp_path: Path) -> None:
        assert crests_dir(tmp_path) == tmp_path / "crests"

    def test_catalog_path(self, tmp_path: Path) -> None:
        assert catalog_path(tmp_path) == tmp_path / "catalog.sqlite"

    def test_logs_dir(self, tmp_path: Path) -> None:
        assert logs_dir(tmp_path) == tmp_path / "logs"

    def test_reports_dir(self, tmp_path: Path) -> None:
        assert reports_dir(tmp_path) == tmp_path / "reports"


# ---------------------------------------------------------------------------
# Canonical path construction
# ---------------------------------------------------------------------------

class TestCanonicalPathConstruction:
    def test_events_path_structure(self, tmp_path: Path) -> None:
        p = events_path(tmp_path, _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        expected = (
            tmp_path / "events" / _TORNEO / _TEAM / _RIVAL / _FECHA
            / f"{_MATCH_ID}.events.json"
        )
        assert p == expected

    def test_raw_path_structure(self, tmp_path: Path) -> None:
        p = raw_path(tmp_path, _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        expected = (
            tmp_path / "raw" / _TORNEO / _TEAM / _RIVAL / _FECHA
            / f"{_MATCH_ID}.matchevent.json"
        )
        assert p == expected

    def test_events_and_raw_share_only_base(self, tmp_path: Path) -> None:
        """Events and raw paths diverge immediately at the second component."""
        ep = events_path(tmp_path, _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        rp = raw_path(tmp_path, _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        assert ep.parts[len(tmp_path.parts)] == "events"
        assert rp.parts[len(tmp_path.parts)] == "raw"

    def test_events_path_extension(self, tmp_path: Path) -> None:
        p = events_path(tmp_path, _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        assert p.suffix == ".json"
        assert p.name == f"{_MATCH_ID}.events.json"

    def test_raw_path_extension(self, tmp_path: Path) -> None:
        p = raw_path(tmp_path, _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        assert p.name == f"{_MATCH_ID}.matchevent.json"

    def test_players_file_int_year(self, tmp_path: Path) -> None:
        p = players_file(tmp_path, 2026)
        assert p == tmp_path / "2026" / "players" / "players_2026.json"

    def test_players_file_str_year(self, tmp_path: Path) -> None:
        p = players_file(tmp_path, "2026")
        assert p == tmp_path / "2026" / "players" / "players_2026.json"

    def test_crest_file_default_png(self, tmp_path: Path) -> None:
        p = crest_file(tmp_path, "rosario-central", year=2026)
        assert p == tmp_path / "2026" / "crests" / "rosario-central.png"

    def test_crest_file_custom_ext(self, tmp_path: Path) -> None:
        p = crest_file(tmp_path, "boca-juniors", ext="webp", year=2026)
        assert p == tmp_path / "2026" / "crests" / "boca-juniors.webp"

    def test_crest_file_strips_leading_dot(self, tmp_path: Path) -> None:
        p = crest_file(tmp_path, "banfield", ext=".PNG", year=2026)
        assert p == tmp_path / "2026" / "crests" / "banfield.png"

    def test_different_data_roots_produce_different_paths(self) -> None:
        p1 = events_path(Path("/data1"), _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        p2 = events_path(Path("/data2"), _TORNEO, _TEAM, _RIVAL, _FECHA, _MATCH_ID)
        assert p1 != p2
        # Use Path.parts for platform-independent root check
        assert p1.parts[0] in {"/", "\\"}  # absolute
        assert "data1" in p1.parts
        assert "data2" in p2.parts


# ---------------------------------------------------------------------------
# Layout recognisers — canonical year layout (6 segments)
# ---------------------------------------------------------------------------

class TestIsCanonicalLayout:
    def test_canonical_year_layout(self) -> None:
        parts = ("2026", "apertura", _TEAM, _RIVAL, "fecha-01", f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is True

    def test_date_path_is_not_canonical(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, _FECHA, f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is False

    def test_not_canonical_when_four_segments(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is False

    def test_not_canonical_when_three_segments(self) -> None:
        parts = (_TORNEO, _FECHA, f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is False

    def test_not_canonical_when_date_at_wrong_position(self) -> None:
        # Date in position 1 (index 1) instead of position 3 → not canonical
        parts = (_TORNEO, _FECHA, _RIVAL, _TEAM, f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is False

    def test_not_canonical_when_six_segments(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, _FECHA, "extra", f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is False

    def test_not_canonical_when_no_date(self) -> None:
        # Five segments but no date → not canonical
        parts = (_TORNEO, _TEAM, _RIVAL, "no-date-here", f"{_MATCH_ID}.events.json")
        assert is_canonical_layout(parts) is False


# ---------------------------------------------------------------------------
# Layout recognisers — perspective without date (4 segments)
# ---------------------------------------------------------------------------

class TestIsPerspectiveWithoutDate:
    def test_four_segments_no_date(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, f"{_MATCH_ID}.events.json")
        assert is_perspective_without_date(parts) is True

    def test_not_perspective_without_date_when_five_segments(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, _FECHA, f"{_MATCH_ID}.events.json")
        assert is_perspective_without_date(parts) is False

    def test_not_perspective_without_date_when_three_segments(self) -> None:
        parts = (_TORNEO, _FECHA, f"{_MATCH_ID}.events.json")
        assert is_perspective_without_date(parts) is False

    def test_four_segments_with_date_in_pos1_is_not_perspective_without_date(
        self,
    ) -> None:
        # Four segments but second element looks like a date → not this layout
        parts = (_TORNEO, _FECHA, _RIVAL, f"{_MATCH_ID}.events.json")
        assert is_perspective_without_date(parts) is False


# ---------------------------------------------------------------------------
# Layout recognisers — legacy date (3 segments)
# ---------------------------------------------------------------------------

class TestIsLegacyDateLayout:
    def test_three_segments_date_in_position_1(self) -> None:
        parts = (_TORNEO, _FECHA, f"{_MATCH_ID}.events.json")
        assert is_legacy_date_layout(parts) is True

    def test_not_legacy_when_four_segments(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, f"{_MATCH_ID}.events.json")
        assert is_legacy_date_layout(parts) is False

    def test_not_legacy_when_five_segments(self) -> None:
        parts = (_TORNEO, _TEAM, _RIVAL, _FECHA, f"{_MATCH_ID}.events.json")
        assert is_legacy_date_layout(parts) is False

    def test_not_legacy_when_no_date_in_position_1(self) -> None:
        # Three segments but position 1 is not a date
        parts = (_TORNEO, _TEAM, f"{_MATCH_ID}.events.json")
        assert is_legacy_date_layout(parts) is False


# ---------------------------------------------------------------------------
# Mutual exclusivity of the three recognisers
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("parts,expected_canonical,expected_no_date,expected_legacy", [
    # year layout
    (("2026", "apertura", _TEAM, _RIVAL, "fecha-01", "f.events.json"), True, False, False),
    # old 5-segment date path
    ((_TORNEO, _TEAM, _RIVAL, _FECHA, "f.events.json"), False, False, False),
    # perspective without date
    ((_TORNEO, _TEAM, _RIVAL, "f.events.json"), False, True, False),
    # legacy date
    ((_TORNEO, _FECHA, "f.events.json"), False, False, True),
    # unknown / unrecognised
    (("only-one",), False, False, False),
    ((_TORNEO, _TEAM, _RIVAL, _FECHA, "extra", "f.events.json"), False, False, False),
])
def test_recognisers_are_mutually_exclusive(
    parts: tuple[str, ...],
    expected_canonical: bool,
    expected_no_date: bool,
    expected_legacy: bool,
) -> None:
    assert is_canonical_layout(parts)        == expected_canonical
    assert is_perspective_without_date(parts) == expected_no_date
    assert is_legacy_date_layout(parts)       == expected_legacy
