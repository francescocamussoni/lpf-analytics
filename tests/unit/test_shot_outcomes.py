"""Shot-map outcome classifier (T014)."""

from __future__ import annotations

from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.viz.shot_outcomes import ShotOutcomeClassifier


def _event(**overrides: object) -> CanonicalEvent:
    values: dict = {
        "event_id": "1",
        "seq": 1,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_name": "shot",
        "raw_type_id": 13,
        "outcome": "miss",
        "team_id": "t1",
        "player_id": "p1",
        "x": 90.0,
        "y": 40.0,
        "end_x": None,
        "end_y": None,
        "body_part": None,
        "fast_break": False,
        "on_target": False,
        "head_pass": False,
        "from_set_piece": False,
        "own_goal": False,
        "blocked": False,
        "is_penalty": False,
        "located": True,
    }
    values.update(overrides)
    return CanonicalEvent(**values)


def test_classify_goal_is_goles_not_al_arco() -> None:
    classifier = ShotOutcomeClassifier()
    event = _event(outcome="goal", raw_type_id=16, on_target=True)
    assert classifier.classify(event) == "goles"


def test_classify_post_is_palos() -> None:
    assert ShotOutcomeClassifier().classify(_event(outcome="post", raw_type_id=14)) == "palos"


def test_classify_blocked_outcome_is_bloqueados() -> None:
    event = _event(outcome="blocked", raw_type_id=15, blocked=True, on_target=False)
    assert ShotOutcomeClassifier().classify(event) == "bloqueados"


def test_blocked_flag_beats_saved_outcome() -> None:
    event = _event(outcome="saved", raw_type_id=15, blocked=True, on_target=False)
    assert ShotOutcomeClassifier().classify(event) == "bloqueados"


def test_classify_saved_is_al_arco() -> None:
    event = _event(outcome="saved", raw_type_id=15, on_target=True)
    assert ShotOutcomeClassifier().classify(event) == "al_arco"


def test_on_target_without_goal_is_al_arco() -> None:
    event = _event(outcome="miss", on_target=True)
    assert ShotOutcomeClassifier().classify(event) == "al_arco"


def test_classify_miss_is_desviados() -> None:
    assert ShotOutcomeClassifier().classify(_event(outcome="miss")) == "desviados"


def test_select_shots_excludes_own_goals_and_non_shots() -> None:
    classifier = ShotOutcomeClassifier()
    goal = _event(event_id="g", outcome="goal", type_name="shot")
    own = _event(event_id="og", outcome="own_goal", type_name="shot", own_goal=True)
    pas = _event(event_id="p", type_name="pass", outcome="success")
    selected = classifier.select_shots([goal, own, pas])
    assert [event.event_id for event in selected] == ["g"]
