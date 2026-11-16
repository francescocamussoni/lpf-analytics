"""Player action-xT grid: twenty cells, one credit per action."""

from __future__ import annotations

from lpf.analytics.analysis.player_action_xt import (
    CELL_IDS,
    PlayerAction,
    cell_id_for,
    pack_player_actions,
)
from lpf.analytics.models.pitch import CENTRE_CIRCLE_RADIUS, PITCH_LENGTH, PITCH_WIDTH


def test_grid_has_twenty_cells() -> None:
    assert len(CELL_IDS) == 20
    assert len(set(CELL_IDS)) == 20
    assert CENTRE_CIRCLE_RADIUS == 9.15


def test_own_box_is_one_cell() -> None:
    cell = cell_id_for(8.0, PITCH_WIDTH / 2.0)
    assert cell == "box-own"
    assert cell_id_for(PITCH_LENGTH / 2.0, PITCH_WIDTH / 2.0) != cell


def test_wing_point_lands_in_its_column() -> None:
    own_front = 16.5
    column = cell_id_for(own_front + 1.0, 13.84 / 2.0)
    assert column == "wing-top-1"
    assert cell_id_for(own_front - 1.0, 13.84 / 2.0) == "wing-top-0"
    assert cell_id_for(own_front + 1.0, (54.16 + PITCH_WIDTH) / 2.0) == "wing-bottom-1"


def test_drawn_box_front_is_not_inside_the_area() -> None:
    assert cell_id_for(16.5, PITCH_WIDTH / 2.0) != "box-own"
    assert cell_id_for(16.49, PITCH_WIDTH / 2.0) == "box-own"
    assert cell_id_for(10.0, 13.83) == "wing-top-0"
    assert cell_id_for(10.0, 13.84) == "box-own"


def test_right_of_the_circle_is_the_opponent_half() -> None:
    half = PITCH_LENGTH / 2.0
    cell = cell_id_for(half + 1.0, PITCH_WIDTH / 2.0)
    assert cell == "lane-opp-circle"
    assert cell_id_for(half - 1.0, PITCH_WIDTH / 2.0) == "lane-own-circle"


def test_opponent_box_does_not_mix_with_the_lane() -> None:
    cell = cell_id_for(88.5 + 1.0, PITCH_WIDTH / 2.0)
    assert cell == "box-opp"
    assert cell != "lane-opp-circle"


def test_action_is_credited_once() -> None:
    own_front = 16.5
    action = PlayerAction(
        event_id="pass-1",
        kind="pass",
        x0=own_front + 2.0,
        y0=PITCH_WIDTH / 2.0,
        x1=8.0,
        y1=PITCH_WIDTH / 2.0,
        threat=0.25,
        minute=18,
        fecha="fecha-08",
    )
    shot = PlayerAction(
        event_id="shot-1",
        kind="shot",
        x0=90.0,
        y0=34.0,
        x1=100.0,
        y1=34.0,
        threat=0.4,
        minute=19,
        fecha="fecha-08",
    )
    result = pack_player_actions(
        [action, shot],
        scope="match",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=1,
    )
    cells = {row["cell_id"]: row["threat"] for row in result["cells"]}
    assert cells["lane-own-circle"] == 0.25
    assert cells["box-own"] == 0.0
    assert sum(cells.values()) == 0.25
    assert result["threat"] == 0.25
    assert result["n_actions"] == 1
    assert len(result["points"]) == 1
    assert result["points"][0] == {"x": own_front + 2.0, "y": PITCH_WIDTH / 2.0}


def test_top_three_leave_the_grid_and_carry_the_label() -> None:
    actions = [
        PlayerAction(
            event_id=f"a{index}",
            kind="carry" if index == 2 else "pass",
            x0=20.0,
            y0=10.0,
            x1=40.0 + index,
            y1=34.0,
            threat=threat,
            minute=10 + index,
            fecha="fecha-08",
        )
        for index, threat in enumerate((0.1, 0.4, 0.05, 0.3, 0.2))
    ]
    match = pack_player_actions(
        actions,
        scope="match",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=1,
        rival="newell-s-old-boys",
        fecha="fecha-08",
    )
    threats = [row["threat"] for row in match["highlights"]]
    assert threats == [0.4, 0.3, 0.2]
    assert match["highlights"][0]["label"] == "Minuto 11"
    tournament = pack_player_actions(
        actions,
        scope="tournament",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=8,
    )
    assert tournament["highlights"][0]["label"] == "fecha 8 · minuto 11"


def test_short_actions_stay_off_the_side_column() -> None:
    short = PlayerAction(
        event_id="short",
        kind="pass",
        x0=40.0,
        y0=34.0,
        x1=44.0,
        y1=34.0,
        threat=0.9,
        minute=10,
        fecha="fecha-08",
    )
    long = PlayerAction(
        event_id="long",
        kind="pass",
        x0=40.0,
        y0=34.0,
        x1=46.0,
        y1=34.0,
        threat=0.1,
        minute=20,
        fecha="fecha-08",
    )
    result = pack_player_actions(
        [short, long],
        scope="match",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=1,
    )
    assert result["n_actions"] == 2
    assert result["threat"] == 1.0
    assert [row["threat"] for row in result["highlights"]] == [0.1]


def test_tournament_average_uses_possession() -> None:
    action = PlayerAction(
        event_id="pass-1",
        kind="pass",
        x0=20.0,
        y0=34.0,
        x1=40.0,
        y1=34.0,
        threat=1.0,
        minute=12,
        fecha="fecha-01",
    )
    result = pack_player_actions(
        [action],
        scope="tournament",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=4,
        possession=0.5,
    )
    assert result["possession"] == 0.5
    assert result["threat_per_match"] == 0.25
    assert result["threat_per_match_possession"] == 0.5
    match = pack_player_actions(
        [action],
        scope="match",
        equipo="rosario-central",
        anio=2026,
        torneo="clausura",
        jugador_id="p1",
        jugador_name="Franco Ibarra",
        n_matches=1,
        possession=0.5,
    )
    assert match["possession"] is None
    assert match["threat_per_match_possession"] is None
