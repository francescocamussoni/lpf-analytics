import pytest

from lpf.scraping.domain.stage import (
    MatchPlacement,
    StageClassificationError,
    placement_from_match_info,
)


def _info(stage: str, week: str | None, year: str = "2025") -> dict:
    info: dict = {
        "tournamentCalendar": {"name": year},
        "stage": {"name": stage},
    }
    if week is not None:
        info["week"] = week
    return info


def test_2025_regular_and_rounds():
    assert placement_from_match_info(_info("1st Phase", "10")) == MatchPlacement(
        "2025", "apertura", "fecha-10"
    )
    assert placement_from_match_info(_info("2nd Phase", "1")) == MatchPlacement(
        "2025", "clausura", "fecha-01"
    )
    assert placement_from_match_info(_info("1st Phase - 8th Finals", None)) == MatchPlacement(
        "2025", "apertura", "octavos"
    )
    assert placement_from_match_info(_info("2nd Phase - Quarter-finals", None)) == MatchPlacement(
        "2025", "clausura", "cuartos"
    )
    assert placement_from_match_info(_info("1st Phase - Semi-finals", None)) == MatchPlacement(
        "2025", "apertura", "semifinal"
    )
    assert placement_from_match_info(_info("2nd Phase - Final", None)) == MatchPlacement(
        "2025", "clausura", "final"
    )


def test_2026_names_and_week_padding():
    assert placement_from_match_info(_info("Apertura", "5", "2026")) == MatchPlacement(
        "2026", "apertura", "fecha-05"
    )
    assert placement_from_match_info(_info("Clausura", "16", "2026")) == MatchPlacement(
        "2026", "clausura", "fecha-16"
    )
    assert placement_from_match_info(_info("Apertura - 8th Finals", None, "2026")) == MatchPlacement(
        "2026", "apertura", "octavos"
    )
    assert placement_from_match_info(_info("Clausura - 8th Finals", None, "2026")) == MatchPlacement(
        "2026", "clausura", "octavos"
    )


def test_unknown_stage_raises():
    with pytest.raises(StageClassificationError) as exc:
        placement_from_match_info(_info("Group Stage", "1"))
    assert exc.value.stage_name == "Group Stage"
