"""Position expected-threat fit on the open-play fixture."""

from __future__ import annotations

import inspect
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from lpf import analytics
from lpf.analytics.analysis.xt_surface import iter_carries
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import zone_index

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"


@pytest.fixture
def xt_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copytree(_FIXTURES, tmp_path / "events" / "xt-torneo")
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    return tmp_path


def test_fit_counts_open_play_once(xt_root: Path) -> None:
    surface, metrics = analytics.fit_xt_surface()
    assert metrics["n_matches"] == 3
    assert metrics["n_excluded"] == 1
    assert metrics["iterations"] == 5
    assert metrics["open_play"] is True
    assert metrics["bins_x"] == 16
    assert metrics["bins_y"] == 12
    assert metrics["n_passes"] == 13
    assert metrics["n_carries"] == 1
    assert metrics["n_shots"] == 2
    assert metrics["n_goals"] == 1
    assert surface.n_matches == 3
    assert len(surface.match_ids) == len(set(surface.match_ids)) == 3
    assert "xt_match_001" in surface.match_ids
    assert "xt_match_002" not in surface.match_ids
    assert surface.iterations == 5
    assert surface.version == 3


def test_fit_is_deterministic(xt_root: Path) -> None:
    first, _ = analytics.fit_xt_surface()
    second, _ = analytics.fit_xt_surface()
    assert first.xt == second.xt
    assert first.transition == second.transition


def test_probabilities_and_five_updates(xt_root: Path) -> None:
    surface, _metrics = analytics.fit_xt_surface()
    shot = np.asarray(surface.shot_probability, dtype=float)
    goal = np.asarray(surface.goal_probability, dtype=float)
    move = np.asarray(surface.move_probability, dtype=float)
    transition = np.asarray(surface.transition, dtype=float)
    for index, (moves, shots) in enumerate(zip(surface.move_count, surface.shot_count, strict=True)):
        if moves + shots > 0:
            assert move[index] == pytest.approx(1.0 - shot[index])
        else:
            assert move[index] == 0.0
            assert shot[index] == 0.0
            assert goal[index] == 0.0
            assert surface.xt[index] == 0.0
            assert transition[index].sum() == 0.0
    first = shot * goal
    value = np.zeros(192)
    value = first.copy()
    for _ in range(4):
        value = shot * goal + move * (transition @ value)
    assert np.allclose(value, surface.xt)
    assert not np.allclose(first, surface.xt)


def test_fit_rejects_selectors_and_xg(xt_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("fit_xt_surface must not call fit_xg_model")

    monkeypatch.setattr(analytics, "fit_xg_model", _boom)
    with pytest.raises(ValueError):
        analytics.fit_xt_surface(torneo="liga-profesional-argentina-2026")
    signature = inspect.signature(analytics.fit_xt_surface)
    assert "xg_model" not in signature.parameters
    analytics.fit_xt_surface()


class _FixedXG:
    def __init__(self, value: float) -> None:
        self.value = value

    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        scored = {"open_play", "fast_break"}
        return [
            self.value
            if event.type_name == "shot"
            and event.shot_situation in scored
            and not event.own_goal
            else 0.0
            for event in events
        ]


def test_goal_probability_is_mean_packaged_xg(
    xt_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "lpf.analytics.analysis.xt_surface._packaged_xg",
        lambda: _FixedXG(0.25),
    )
    surface, metrics = analytics.fit_xt_surface()
    assert metrics["n_goals"] == 1
    scored = [
        index
        for index, shots in enumerate(surface.shot_count)
        if shots > 0
    ]
    assert scored
    for index in scored:
        assert surface.goal_probability[index] == pytest.approx(0.25)
        assert surface.goal_probability[index] != pytest.approx(
            surface.goal_count[index] / surface.shot_count[index]
        )


def _action(**kwargs: object) -> CanonicalEvent:
    values: dict[str, object] = {
        "event_id": "e",
        "seq": 1,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_name": "pass",
        "raw_type_id": 1,
        "outcome": "success",
        "team_id": "t-home",
        "player_id": "passer",
        "x": 20.0,
        "y": 40.0,
        "end_x": 40.0,
        "end_y": 40.0,
        "body_part": None,
        "fast_break": False,
        "on_target": None,
        "head_pass": False,
        "from_set_piece": False,
    }
    values.update(kwargs)
    return CanonicalEvent(**values)  # type: ignore[arg-type]


def test_carry_uses_the_next_teammate_action() -> None:
    origin = zone_index(40.0, 40.0)
    destination = zone_index(70.0, 40.0)
    assert origin is not None and destination is not None and origin != destination
    carries = iter_carries(
        [
            _action(event_id="pass", player_id="passer"),
            _action(
                event_id="touch",
                seq=2,
                minute=11,
                type_name="ball_touch",
                raw_type_id=61,
                outcome=None,
                player_id="mate",
                x=70.0,
                y=40.0,
                end_x=None,
                end_y=None,
            ),
        ]
    )
    assert len(carries) == 1
    assert carries[0].player_id == "mate"
    assert carries[0].origin == origin
    assert carries[0].destination == destination


def test_carry_stops_at_an_opponent_touch() -> None:
    events = [
        _action(event_id="pass", player_id="passer"),
        _action(
            event_id="rival",
            seq=2,
            minute=11,
            team_id="t-away",
            player_id="rival",
            x=50.0,
            y=40.0,
            end_x=None,
            end_y=None,
        ),
        _action(
            event_id="touch",
            seq=3,
            minute=12,
            type_name="ball_touch",
            raw_type_id=61,
            outcome=None,
            player_id="mate",
            x=70.0,
            y=40.0,
            end_x=None,
            end_y=None,
        ),
    ]
    assert iter_carries(events) == []


def test_set_piece_pass_does_not_start_a_carry() -> None:
    events = [
        _action(event_id="throw", from_set_piece=True),
        _action(
            event_id="touch",
            seq=2,
            minute=11,
            type_name="ball_touch",
            raw_type_id=61,
            outcome=None,
            player_id="mate",
            x=70.0,
            y=40.0,
            end_x=None,
            end_y=None,
        ),
    ]
    assert iter_carries(events) == []


def test_same_zone_carry_is_recorded() -> None:
    events = [
        _action(event_id="pass", x=20.0, y=40.0, end_x=22.0, end_y=40.0),
        _action(
            event_id="touch",
            seq=2,
            minute=11,
            type_name="ball_touch",
            raw_type_id=61,
            outcome=None,
            player_id="mate",
            x=21.0,
            y=40.0,
            end_x=None,
            end_y=None,
        ),
    ]
    carries = iter_carries(events)
    assert len(carries) == 1
    assert carries[0].origin == carries[0].destination


def test_same_player_does_not_carry() -> None:
    events = [
        _action(event_id="pass", player_id="passer"),
        _action(
            event_id="again",
            seq=2,
            minute=11,
            player_id="passer",
            x=70.0,
            y=40.0,
            end_x=None,
            end_y=None,
        ),
    ]
    assert iter_carries(events) == []


def test_fit_counts_a_carry_in_the_grid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "lpf.analytics.analysis.xt_surface._packaged_xg",
        lambda: _FixedXG(0.0),
    )
    folder = tmp_path / "events" / "carry-torneo" / "home-fc" / "away-fc" / "2026-09-01"
    folder.mkdir(parents=True)
    payload = {
        "source_match_id": "carry_match",
        "season_slug": "carry-torneo",
        "kickoff_date": "2026-09-01",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "coverage": "complete",
        "events": [
            {
                "event_id": "pass-ok",
                "seq": 1,
                "period": 1,
                "minute": 10,
                "second": 0,
                "type_id": 1,
                "team_id": "t-home",
                "player_id": "passer",
                "x": 20,
                "y": 50,
                "outcome": 1,
                "qualifiers": [
                    {"qualifierId": 140, "value": "40"},
                    {"qualifierId": 141, "value": "50"},
                ],
            },
            {
                "event_id": "touch",
                "seq": 2,
                "period": 1,
                "minute": 11,
                "second": 0,
                "type_id": 61,
                "team_id": "t-home",
                "player_id": "mate",
                "x": 70,
                "y": 50,
                "qualifiers": [],
            },
        ],
    }
    (folder / "carry_match.events.json").write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    analytics.configure(data_root=tmp_path)
    DataLoader.get_instance().clear_cache()
    surface, metrics = analytics.fit_xt_surface()
    assert metrics["n_passes"] == 1
    assert metrics["n_carries"] == 1
    # Opta (40, 50) -> StatsBomb (48, 40); Opta (70, 50) -> (84, 40).
    start = zone_index(48.0, 40.0)
    end = zone_index(84.0, 40.0)
    assert start is not None and end is not None and start != end
    assert surface.move_count[start] == 1
    assert surface.transition[start][end] == pytest.approx(1.0)
