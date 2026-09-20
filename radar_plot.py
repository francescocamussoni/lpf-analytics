"""
Position-specific player radar plots from Wyscout event data.

Call from Python::

    from plot_RadarPlot import create_radar
    create_radar("H. Kane")

Or from the CLI::

    python plot_RadarPlot.py --player "H. Kane" --player "A. Robertson"

The first run fits xG, builds season metrics and caches them under
``output/radar_cache/``. Later calls only draw the pizza chart.

Wyscout 2017-18 has no StatsBomb Pressure / under_pressure events. Pressures,
pressure regains and pressured long balls are documented approximations.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from mplsoccer import PyPizza
from scipy import stats

pd.options.mode.chained_assignment = None
warnings.filterwarnings("ignore")

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
WYSCOUT_DIR = REPO_ROOT / "wyscout_data"
OUTPUT_DIR = SCRIPT_DIR / "output"
CACHE_VERSION = 2
CACHE_PATH = OUTPUT_DIR / "radar_cache" / f"player_summary_v{CACHE_VERSION}.pkl"

PENALTY_X_MIN = 100 - (16.5 / 105) * 100
PENALTY_HALF_WIDTH_M = 20.16
FINAL_THIRD_X = 200 / 3

# Spatial split on top of Wyscout role (Defender / Midfielder / Forward).
# Thresholds are role-relative medians computed at classification time.

MIN_MINUTES = 400
PRESSURE_WINDOW_S = 5
LONG_BALL_PRESSURE_S = 3

PRESSURE_SUBEVENTS = {"Ground defending duel", "Ground loose ball duel"}
LONG_BALL_SUBEVENTS = {"High pass", "Launch"}
FOOTED_BOX_EVENTS = {"Pass", "Shot", "Others on the ball"}

COUNT_METRICS = (
    "tackles",
    "interceptions",
    "npxG",
    "goals",
    "assists",
    "key_passes",
    "smart_passes",
    "ground_duels_won",
    "successful_dribbles",
    "air_duels_won",
    "turnovers",
    "offsides",
    "receptions_in_box",
    "n_shots",
    "pressures",
    "fouls",
    "pressured_long_balls",
    "unpressured_long_balls",
    "deep_progressions",
    "xg_assisted",
    "op_xg_assisted",
    "pressure_regains",
    "footed_touches_in_box",
    "fouls_won",
)
RATE_METRICS = (
    "passing_pct",
    "tack_dribbled_pct",
    "aerial_win_pct",
    "successful_box_cross_pct",
    "xg_per_shot",
    "shot_touch_pct",
)

POSITION_LABELS = {
    "centre_back": "Centre Backs",
    "fullback": "Fullbacks",
    "midfielder": "Midfielders",
    "attacking_midfielder_winger": "Attacking Midfielders / Wingers",
    "striker": "Strikers",
}

POSITION_PROFILES = {
    "centre_back": {
        "columns": [
            "passing_pct",
            "pressures_adjusted_per90",
            "fouls_adjusted_per90",
            "tack_dribbled_pct",
            "tackles_adjusted_per90",
            "interceptions_adjusted_per90",
            "air_duels_won_adjusted_per90",
            "aerial_win_pct",
            "pressured_long_balls_adjusted_per90",
            "unpressured_long_balls_adjusted_per90",
        ],
        "names": [
            "Passing %",
            "Pressures",
            "Fouls",
            "Tack / Dribbled Past %",
            "Tackles",
            "Interceptions",
            "Aerial Wins",
            "Aerial Win %",
            "Pressured Long Balls",
            "Unpressured Long Balls",
        ],
        "invert": {"fouls_adjusted_per90"},
        "colors": (
            ["green"] * 1
            + ["blue"] * 5
            + ["red"] * 2
            + ["darkorange"] * 2
        ),
    },
    "fullback": {
        "columns": [
            "tackles_adjusted_per90",
            "interceptions_adjusted_per90",
            "pressures_adjusted_per90",
            "deep_progressions_adjusted_per90",
            "passing_pct",
            "successful_dribbles_adjusted_per90",
            "turnovers_adjusted_per90",
            "air_duels_won_adjusted_per90",
            "fouls_adjusted_per90",
            "tack_dribbled_pct",
        ],
        "names": [
            "Tackles",
            "Interceptions",
            "Pressures",
            "Deep Progressions",
            "Passing %",
            "Successful Dribbles",
            "Turnovers",
            "Aerial Wins",
            "Fouls",
            "Tack / Dribbled Past %",
        ],
        "invert": {"turnovers_adjusted_per90", "fouls_adjusted_per90"},
        "colors": (
            ["blue"] * 3
            + ["green"] * 2
            + ["red"] * 3
            + ["darkorange"] * 2
        ),
    },
    "midfielder": {
        "columns": [
            "passing_pct",
            "deep_progressions_adjusted_per90",
            "xg_assisted_adjusted_per90",
            "successful_dribbles_adjusted_per90",
            "fouls_won_adjusted_per90",
            "turnovers_adjusted_per90",
            "pressure_regains_adjusted_per90",
            "pressures_adjusted_per90",
            "tackles_adjusted_per90",
            "interceptions_adjusted_per90",
        ],
        "names": [
            "Passing %",
            "Deep Progressions",
            "xG Assisted",
            "Successful Dribbles",
            "Fouls Won",
            "Turnovers",
            "Pressure Regains",
            "Pressures",
            "Tackles",
            "Interceptions",
        ],
        "invert": {"turnovers_adjusted_per90"},
        "colors": ["green"] * 3 + ["red"] * 3 + ["blue"] * 4,
    },
    "attacking_midfielder_winger": {
        "columns": [
            "npxG_adjusted_per90",
            "n_shots_adjusted_per90",
            "footed_touches_in_box_adjusted_per90",
            "passing_pct",
            "successful_box_cross_pct",
            "op_xg_assisted_adjusted_per90",
            "fouls_won_adjusted_per90",
            "successful_dribbles_adjusted_per90",
            "turnovers_adjusted_per90",
            "pressure_regains_adjusted_per90",
            "xg_per_shot",
            "assists_adjusted_per90",
            "key_passes_adjusted_per90",
            "smart_passes_adjusted_per90",
        ],
        "names": [
            "xG",
            "Shots",
            "Touches in Box",
            "Passing %",
            "Successful Box Cross %",
            "Open Play xG Assisted",
            "Fouls Won",
            "Successful Dribbles",
            "Turnovers",
            "Pressure Regains",
            "xG / Shot",
            "Assists",
            "Key Passes",
            "Smart Passes",
        ],
        "invert": {"turnovers_adjusted_per90"},
        "colors": (
            ["blue"] * 3
            + ["green"] * 3
            + ["red"] * 4
            + ["purple"] * 1
            + ["green"] * 3
        ),
    },
    "striker": {
        "columns": [
            "turnovers_adjusted_per90",
            "offsides_adjusted_per90",
            "npxG_adjusted_per90",
            "goals_adjusted_per90",
            "xg_per_shot",
            "shot_touch_pct",
            "receptions_in_box_adjusted_per90",
            "ground_duels_won_adjusted_per90",
            "successful_dribbles_adjusted_per90",
            "air_duels_won_adjusted_per90",
            "assists_adjusted_per90",
            "smart_passes_adjusted_per90",
        ],
        "names": [
            "Turnovers",
            "Offsides",
            "xG",
            "Goals",
            "xG per Shot",
            "Shot Touch %",
            "Receptions in Box",
            "Offensive Ground Duels Won",
            "Successful Dribbles",
            "Air Duels Won",
            "Assists",
            "Smart Passes",
        ],
        "invert": {"turnovers_adjusted_per90", "offsides_adjusted_per90"},
        "colors": (
            ["darkorange"] * 2
            + ["blue"] * 4
            + ["red"] * 4
            + ["green"] * 2
        ),
    },
}

_SUMMARY_CACHE = None


def has_tag(tags, tag_id):
    return {"id": tag_id} in tags


def tag_id_set(tags):
    if not isinstance(tags, list):
        return set()
    return {item["id"] for item in tags if isinstance(item, dict) and "id" in item}


def decode_wyscout_text(value):
    if not isinstance(value, str) or "\\u" not in value:
        return value
    try:
        return value.encode("utf-8").decode("unicode_escape")
    except UnicodeDecodeError:
        return value


def in_penalty_box(x, y):
    return (x >= PENALTY_X_MIN) & ((y - 50).abs() * 68 / 100 <= PENALTY_HALF_WIDTH_M)


def add_abs_time(match_df):
    match_df = match_df.copy()
    match_df["eventSec_abs"] = match_df["eventSec"]
    first_half = match_df.loc[match_df["matchPeriod"] == "1H", "eventSec"]
    if len(first_half) > 0:
        offset = float(first_half.max())
        match_df.loc[match_df["matchPeriod"] == "2H", "eventSec_abs"] = (
            match_df.loc[match_df["matchPeriod"] == "2H", "eventSec"] + offset
        )
    return match_df


def add_tag_sets(df):
    out = df.copy()
    out["_tag_ids"] = out["tags"].map(tag_id_set)
    return out


def start_xy(df):
    out = df.copy()
    out["x"] = out["positions"].map(lambda cell: cell[0]["x"])
    out["y"] = out["positions"].map(lambda cell: cell[0]["y"])
    return out


def end_xy(df):
    out = df.copy()
    out["end_x"] = out["positions"].map(lambda cell: cell[1]["x"])
    out["end_y"] = out["positions"].map(lambda cell: cell[1]["y"])
    return out


##############################################################################
# xG
# ----------------------------


def assign_shot_xg(df):
    """Fit header / non-header logistic models and attach npxG to open-play shots."""
    shots = df.loc[df["eventName"] == "Shot"].copy()
    shots["X"] = shots.positions.apply(lambda cell: (100 - cell[0]["x"]) * 105 / 100)
    shots["C"] = shots.positions.apply(lambda cell: abs(cell[0]["y"] - 50) * 68 / 100)
    shots["Distance"] = np.sqrt(shots["X"] ** 2 + shots["C"] ** 2)
    shots["Angle"] = np.where(
        np.arctan(7.32 * shots["X"] / (shots["X"] ** 2 + shots["C"] ** 2 - (7.32 / 2) ** 2)) > 0,
        np.arctan(7.32 * shots["X"] / (shots["X"] ** 2 + shots["C"] ** 2 - (7.32 / 2) ** 2)),
        np.arctan(7.32 * shots["X"] / (shots["X"] ** 2 + shots["C"] ** 2 - (7.32 / 2) ** 2)) + np.pi,
    )
    shots["Goal"] = shots["_tag_ids"].map(lambda s: 1 if 101 in s else 0).astype(object)
    shots["is_header"] = shots["_tag_ids"].map(lambda s: 403 in s)
    headers = shots.loc[shots["is_header"]]
    non_headers = shots.loc[~shots["is_header"]]

    headers_model = smf.glm(
        formula="Goal ~ Distance + Angle",
        data=headers,
        family=sm.families.Binomial(),
    ).fit()
    nonheaders_model = smf.glm(
        formula="Goal ~ Distance + Angle",
        data=non_headers,
        family=sm.families.Binomial(),
    ).fit()

    b_head = headers_model.params
    headers = headers.assign(
        xG=1
        / (
            1
            + np.exp(
                b_head.iloc[0]
                + b_head.iloc[1] * headers["Distance"]
                + b_head.iloc[2] * headers["Angle"]
            )
        )
    )
    b_nhead = nonheaders_model.params
    non_headers = non_headers.assign(
        xG=1
        / (
            1
            + np.exp(
                b_nhead.iloc[0]
                + b_nhead.iloc[1] * non_headers["Distance"]
                + b_nhead.iloc[2] * non_headers["Angle"]
            )
        )
    )
    return pd.concat([headers, non_headers], ignore_index=True)


def player_npxg(shots_xg):
    xg_sum = shots_xg.groupby(["playerId"]).agg(
        npxG=("xG", "sum"),
        n_shots=("xG", "count"),
    ).reset_index()
    xg_sum["xg_per_shot"] = np.where(
        xg_sum["n_shots"] > 0,
        xg_sum["npxG"] / xg_sum["n_shots"],
        0,
    )
    return xg_sum


##############################################################################
# Count metrics
# ----------------------------


def passing_stats(df):
    passes = df.loc[df["eventName"] == "Pass"]
    attempted = passes.groupby("playerId").size().rename("passes_attempted")
    accurate = (
        passes.loc[passes["_tag_ids"].map(lambda s: 1801 in s)]
        .groupby("playerId")
        .size()
        .rename("passes_accurate")
    )
    out = pd.concat([attempted, accurate], axis=1).reset_index().fillna(0)
    out["passing_pct"] = np.where(
        out["passes_attempted"] > 0,
        100 * out["passes_accurate"] / out["passes_attempted"],
        0,
    )
    return out[["playerId", "passes_attempted", "passes_accurate", "passing_pct"]]


def deep_progressions(df):
    """Accurate passes into the final third plus accelerations that enter it."""
    passes = end_xy(start_xy(df.loc[df["eventName"] == "Pass"].copy()))
    accurate = passes.loc[passes["_tag_ids"].map(lambda s: 1801 in s)]
    prog_passes = accurate.loc[
        (accurate["x"] <= FINAL_THIRD_X) & (accurate["end_x"] > FINAL_THIRD_X)
    ]
    acc = end_xy(start_xy(df.loc[df["subEventName"] == "Acceleration"].copy()))
    prog_acc = acc.loc[(acc["x"] <= FINAL_THIRD_X) & (acc["end_x"] > FINAL_THIRD_X)]
    counts = pd.concat(
        [
            prog_passes.groupby("playerId").size(),
            prog_acc.groupby("playerId").size(),
        ],
        axis=1,
    ).fillna(0).sum(axis=1).rename("deep_progressions")
    return counts.reset_index()


def receptions_in_box(df):
    df = df.copy()
    df["nextPlayerId"] = df["playerId"].shift(-1)
    passes = end_xy(df.loc[df["eventName"] == "Pass"].copy())
    accurate = passes.loc[passes["_tag_ids"].map(lambda s: 1801 in s)]
    box_passes = accurate.loc[in_penalty_box(accurate["end_x"], accurate["end_y"])]
    box_player = box_passes.groupby(["nextPlayerId"]).size().reset_index(name="receptions_in_box")
    box_player.rename(columns={"nextPlayerId": "playerId"}, inplace=True)
    return box_player


def footed_touches_in_box(df):
    """Successful footed on-ball actions starting inside the box (including shots)."""
    actions = start_xy(df.loc[df["eventName"].isin(FOOTED_BOX_EVENTS)].copy())
    in_box = actions.loc[in_penalty_box(actions["x"], actions["y"])]
    not_header = in_box.loc[~in_box["_tag_ids"].map(lambda s: 403 in s)]
    is_shot = not_header["eventName"] == "Shot"
    is_touch = not_header["subEventName"] == "Touch"
    is_acc_pass = (not_header["eventName"] == "Pass") & not_header["_tag_ids"].map(
        lambda s: 1801 in s
    )
    kept = not_header.loc[is_shot | is_touch | is_acc_pass]
    return kept.groupby("playerId").size().reset_index(name="footed_touches_in_box")


def box_crosses(df):
    passes = end_xy(df.loc[df["eventName"] == "Pass"].copy())
    accurate = passes.loc[passes["_tag_ids"].map(lambda s: 1801 in s)]
    into_box = accurate.loc[in_penalty_box(accurate["end_x"], accurate["end_y"])]
    n_box = into_box.groupby("playerId").size().rename("box_passes_accurate")
    n_cross = (
        into_box.loc[into_box["subEventName"] == "Cross"]
        .groupby("playerId")
        .size()
        .rename("box_crosses_accurate")
    )
    out = pd.concat([n_box, n_cross], axis=1).reset_index().fillna(0)
    out["successful_box_cross_pct"] = np.where(
        out["box_passes_accurate"] > 0,
        100 * out["box_crosses_accurate"] / out["box_passes_accurate"],
        0,
    )
    return out[["playerId", "successful_box_cross_pct"]]


def turnovers(df):
    inaccurate_pass = (df["eventName"] == "Pass") & df["_tag_ids"].map(lambda s: 1802 in s)
    lost_att_duel = (df["subEventName"] == "Ground attacking duel") & df["_tag_ids"].map(
        lambda s: 701 in s
    )
    missed_ball = df["_tag_ids"].map(lambda s: 1302 in s)
    lost = df.loc[inaccurate_pass | lost_att_duel | missed_ball]
    return lost.groupby("playerId").size().reset_index(name="turnovers")


def offsides(df_raw):
    offs = df_raw.loc[df_raw["eventName"] == "Offside"]
    return offs.groupby("playerId").size().reset_index(name="offsides")


def won_duels(df):
    air = df.loc[df["subEventName"] == "Air duel"]
    wad = air.loc[air["_tag_ids"].map(lambda s: 703 in s)].groupby("playerId").size().rename(
        "air_duels_won"
    )
    ground = df.loc[df["subEventName"] == "Ground attacking duel"]
    wgd = ground.loc[ground["_tag_ids"].map(lambda s: 703 in s)].groupby("playerId").size().rename(
        "ground_duels_won"
    )
    return pd.concat([wgd, wad], axis=1).reset_index().fillna(0)


def successful_dribbles(df):
    attacking = df.loc[df["subEventName"] == "Ground attacking duel"]
    is_take_on = attacking["_tag_ids"].map(lambda s: 503 in s or 504 in s)
    won = attacking["_tag_ids"].map(lambda s: 703 in s)
    dribbles = attacking.loc[is_take_on & won]
    return dribbles.groupby("playerId").size().reset_index(name="successful_dribbles")


def shots_and_touches(df):
    is_shot = (df["eventName"] == "Shot") | df["subEventName"].isin(["Penalty", "Free kick shot"])
    shots = df.loc[is_shot].groupby("playerId").size().reset_index(name="n_shots_all")
    on_ball = df.loc[df["eventName"].isin(["Pass", "Shot", "Duel", "Free Kick", "Others on the ball"])]
    no_contact = on_ball.loc[
        on_ball["subEventName"].isin(["Air duel", "Ground defending duel", "Ground loose ball duel"])
        & on_ball["_tag_ids"].map(lambda s: 701 in s)
    ]
    touches = on_ball.drop(no_contact.index).groupby("playerId").size().reset_index(name="touches")
    return shots.merge(touches, how="outer", on=["playerId"])


def smart_passes(df):
    smart = df.loc[df["subEventName"] == "Smart pass"]
    made = smart.loc[smart["_tag_ids"].map(lambda s: 1801 in s)]
    return made.groupby("playerId").size().reset_index(name="smart_passes")


def goals_assists_key_passes(df):
    shots = df.loc[df["subEventName"] == "Shot"]
    goals = shots.loc[shots["_tag_ids"].map(lambda s: 101 in s)].groupby("playerId").size().rename(
        "goals"
    )
    passes = df.loc[df["eventName"] == "Pass"]
    assists = passes.loc[passes["_tag_ids"].map(lambda s: 301 in s)].groupby("playerId").size().rename(
        "assists"
    )
    key_passes = passes.loc[passes["_tag_ids"].map(lambda s: 302 in s)].groupby(
        "playerId"
    ).size().rename("key_passes")
    return pd.concat([goals, assists, key_passes], axis=1).reset_index().fillna(0)


def defensive_actions(df):
    defending = df.loc[df["subEventName"] == "Ground defending duel"]
    won = defending["_tag_ids"].map(lambda s: 703 in s or 1601 in s)
    lost = defending["_tag_ids"].map(lambda s: 701 in s)
    tackles = defending.loc[won].groupby("playerId").size().rename("tackles")
    dribbled_past = defending.loc[lost].groupby("playerId").size().rename("dribbled_past")

    interceptions = (
        df.loc[df["_tag_ids"].map(lambda s: 1401 in s)]
        .groupby("playerId")
        .size()
        .rename("interceptions")
    )
    air = df.loc[df["subEventName"] == "Air duel"]
    aerial_total = air.groupby("playerId").size().rename("aerial_duels")
    aerial_wins = air.loc[air["_tag_ids"].map(lambda s: 703 in s)].groupby("playerId").size().rename(
        "aerial_wins"
    )
    pressures = (
        df.loc[df["subEventName"].isin(PRESSURE_SUBEVENTS)]
        .groupby("playerId")
        .size()
        .rename("pressures")
    )
    fouls = df.loc[df["eventName"] == "Foul"].groupby("playerId").size().rename("fouls")
    out = pd.concat(
        [tackles, dribbled_past, interceptions, aerial_total, aerial_wins, pressures, fouls],
        axis=1,
    ).reset_index().fillna(0)
    out["tack_dribbled_pct"] = np.where(
        (out["tackles"] + out["dribbled_past"]) > 0,
        100 * out["tackles"] / (out["tackles"] + out["dribbled_past"]),
        0,
    )
    out["aerial_win_pct"] = np.where(
        out["aerial_duels"] > 0,
        100 * out["aerial_wins"] / out["aerial_duels"],
        0,
    )
    return out


def fouls_won(df):
    """Fouled player is the previous event's player when teams differ."""
    fouls = df.loc[df["eventName"] == "Foul", ["playerId", "teamId"]]
    if fouls.empty:
        return pd.DataFrame(columns=["playerId", "fouls_won"])
    prev_player = df["playerId"].shift(1)
    prev_team = df["teamId"].shift(1)
    mask = (df["eventName"] == "Foul") & prev_team.notna() & (prev_team != df["teamId"])
    victims = prev_player.loc[mask]
    return (
        victims.value_counts()
        .rename_axis("playerId")
        .reset_index(name="fouls_won")
    )


def xg_assisted(df, shots_xg):
    """xG of the next same-team shot after an assist tag. OP = Pass (not set-piece)."""
    assists = df.loc[df["_tag_ids"].map(lambda s: 301 in s)].copy()
    shot_cols = ["matchId", "teamId", "eventSec_abs", "xG"]
    shots = shots_xg[shot_cols].sort_values(["matchId", "eventSec_abs"])
    if assists.empty or shots.empty:
        return pd.DataFrame(columns=["playerId", "xg_assisted", "op_xg_assisted"])

    rows = []
    for match_id, a_match in assists.groupby("matchId"):
        s_match = shots.loc[shots["matchId"] == match_id]
        if s_match.empty:
            continue
        for _, assist in a_match.iterrows():
            later = s_match.loc[
                (s_match["teamId"] == assist["teamId"])
                & (s_match["eventSec_abs"] >= assist["eventSec_abs"])
            ]
            if later.empty:
                continue
            xg = float(later.iloc[0]["xG"])
            is_op = assist["eventName"] == "Pass"
            rows.append(
                {
                    "playerId": assist["playerId"],
                    "xg_assisted": xg,
                    "op_xg_assisted": xg if is_op else 0.0,
                }
            )
    if not rows:
        return pd.DataFrame(columns=["playerId", "xg_assisted", "op_xg_assisted"])
    return pd.DataFrame(rows).groupby("playerId", as_index=False).sum()


def long_balls_and_regains(df):
    """
    Pressured long balls: Clearance / tag 1501, or High pass / Launch within 3s
    of a duel by the same player.

    Pressure regains: same team completes a pass or wins a duel within 5s of a
    pressure-proxy event (defending / loose-ball duel).
    """
    long_rows = []
    regain_rows = []
    for _, match_df in df.groupby("matchId", sort=False):
        m = match_df.sort_values("eventSec_abs")
        times = m["eventSec_abs"].to_numpy()
        players = m["playerId"].to_numpy()
        teams = m["teamId"].to_numpy()
        events = m["eventName"].to_numpy()
        subs = m["subEventName"].to_numpy()
        tag_sets = m["_tag_ids"].to_numpy()

        is_duel = events == "Duel"
        is_pressure = np.array([sub in PRESSURE_SUBEVENTS for sub in subs])
        is_clearance = np.array(
            [
                sub == "Clearance" or (isinstance(tags, set) and 1501 in tags)
                for sub, tags in zip(subs, tag_sets)
            ]
        )
        is_long = np.array([sub in LONG_BALL_SUBEVENTS for sub in subs])
        is_acc_pass = np.array(
            [
                event == "Pass" and isinstance(tags, set) and 1801 in tags
                for event, tags in zip(events, tag_sets)
            ]
        )
        is_won_duel = np.array(
            [
                event == "Duel" and isinstance(tags, set) and 703 in tags
                for event, tags in zip(events, tag_sets)
            ]
        )

        n = len(m)
        for i in range(n):
            if is_clearance[i] or is_long[i]:
                pressured = bool(is_clearance[i])
                if is_long[i] and not pressured:
                    t0 = times[i]
                    pid = players[i]
                    j = i - 1
                    while j >= 0 and t0 - times[j] <= LONG_BALL_PRESSURE_S:
                        if players[j] == pid and is_duel[j]:
                            pressured = True
                            break
                        j -= 1
                long_rows.append(
                    {
                        "playerId": players[i],
                        "pressured_long_balls": int(pressured),
                        "unpressured_long_balls": int(is_long[i] and not pressured),
                    }
                )

            if is_pressure[i]:
                t_end = times[i] + PRESSURE_WINDOW_S
                team = teams[i]
                regained = False
                j = i + 1
                while j < n and times[j] <= t_end:
                    if teams[j] == team and (is_acc_pass[j] or is_won_duel[j]):
                        regained = True
                        break
                    j += 1
                if regained:
                    regain_rows.append({"playerId": players[i], "pressure_regains": 1})

    long_df = (
        pd.DataFrame(long_rows).groupby("playerId", as_index=False).sum()
        if long_rows
        else pd.DataFrame(columns=["playerId", "pressured_long_balls", "unpressured_long_balls"])
    )
    regain_df = (
        pd.DataFrame(regain_rows).groupby("playerId", as_index=False).sum()
        if regain_rows
        else pd.DataFrame(columns=["playerId", "pressure_regains"])
    )
    return long_df, regain_df


##############################################################################
# Minutes, possession, positions
# ----------------------------


def load_minutes():
    with open(SCRIPT_DIR / "minutes_played_per_game_England.json", encoding="utf-8") as f:
        minutes_per_game = pd.DataFrame(json.load(f))
    minutes = minutes_per_game.groupby(["playerId"]).minutesPlayed.sum().reset_index()
    primary_team = (
        minutes_per_game.groupby(["playerId"])["teamId"]
        .agg(lambda s: s.mode().iloc[0])
        .reset_index()
    )
    return minutes_per_game, minutes, primary_team


def load_players_and_teams():
    with open(WYSCOUT_DIR / "players.json", encoding="utf-8") as f:
        player_df = pd.DataFrame(json.load(f))
    player_df["shortName"] = player_df["shortName"].map(decode_wyscout_text)
    player_df["roleName"] = player_df["role"].apply(lambda x: x["name"])
    player_df = player_df.rename(columns={"wyId": "playerId"})

    with open(WYSCOUT_DIR / "teams.json", encoding="utf-8") as f:
        teams_df = pd.DataFrame(json.load(f)).rename(columns={"wyId": "teamId", "name": "teamName"})
    teams_df["teamName"] = teams_df["teamName"].map(decode_wyscout_text)
    return player_df, teams_df


def classify_position(role, width, height, cuts):
    if role == "Goalkeeper" or pd.isna(role):
        return None
    if role == "Defender":
        return "centre_back" if width <= cuts["defender_width"] else "fullback"
    if role == "Midfielder":
        if height < cuts["mid_height"] and width < cuts["mid_width"]:
            return "midfielder"
        return "attacking_midfielder_winger"
    if role == "Forward":
        if width > cuts["forward_width"]:
            return "attacking_midfielder_winger"
        return "striker"
    return None


def role_spatial_cuts(frame):
    defs = frame.loc[frame["roleName"] == "Defender", "loc_width"]
    mids = frame.loc[frame["roleName"] == "Midfielder"]
    fw = frame.loc[frame["roleName"] == "Forward", "loc_width"]
    return {
        "defender_width": float(defs.median()) if len(defs) else 18.0,
        "mid_height": float(mids["loc_x"].median()) if len(mids) else 52.0,
        "mid_width": float(mids["loc_width"].median()) if len(mids) else 22.0,
        "forward_width": float(fw.median()) if len(fw) else 18.0,
    }


def player_location_medians(df):
    valid = df.loc[df["playerId"] != 0].copy()
    valid = start_xy(valid)
    loc = valid.groupby("playerId").agg(
        loc_x=("x", "median"),
        loc_width=("y", lambda s: np.median(np.abs(s - 50))),
    ).reset_index()
    return loc


def possession_share(train, minutes_per_game, player_ids):
    possesion_dict = {}
    minutes_needed = minutes_per_game.loc[minutes_per_game["playerId"].isin(player_ids)]
    match_cache = {}
    for match_id, match_df in train.groupby("matchId"):
        match_cache[match_id] = add_abs_time(match_df)

    for _, row in minutes_needed.iterrows():
        player_id, team_id, match_id = row["playerId"], row["teamId"], row["matchId"]
        key = str(player_id)
        if key not in possesion_dict:
            possesion_dict[key] = {"team_passes": 0, "all_passes": 0}
        min_in = row["player_in_min"] * 60
        min_out = row["player_out_min"] * 60
        match_df = match_cache.get(match_id)
        if match_df is None:
            continue
        player_in_match_df = match_df.loc[
            (match_df["eventSec_abs"] > min_in) & (match_df["eventSec_abs"] <= min_out)
        ]
        all_passes = player_in_match_df.loc[player_in_match_df["eventName"].isin(["Pass", "Duel"])]
        if len(all_passes) > 0:
            no_contact = all_passes.loc[
                all_passes["subEventName"].isin(
                    ["Air duel", "Ground defending duel", "Ground loose ball duel"]
                )
                & all_passes["_tag_ids"].map(lambda s: 701 in s)
            ]
            all_passes = all_passes.drop(no_contact.index)
        team_passes = all_passes.loc[all_passes["teamId"] == team_id]
        possesion_dict[key]["team_passes"] += len(team_passes)
        possesion_dict[key]["all_passes"] += len(all_passes)

    percentage_dict = {
        key: (value["team_passes"] / value["all_passes"] if value["all_passes"] > 0 else 0)
        for key, value in possesion_dict.items()
    }
    percentage_df = pd.DataFrame(percentage_dict.items(), columns=["playerId", "possesion"])
    percentage_df["playerId"] = percentage_df["playerId"].astype(int)
    return percentage_df


def add_display_metrics(frame):
    out = pd.DataFrame(
        {
            "playerId": frame["playerId"],
            "shortName": frame["shortName"],
            "teamName": frame["teamName"],
            "roleName": frame["roleName"],
            "position_group": frame["position_group"],
            "minutesPlayed": frame["minutesPlayed"],
            "possesion": frame["possesion"],
            "loc_x": frame["loc_x"],
            "loc_width": frame["loc_width"],
        }
    )
    minutes = frame["minutesPlayed"].replace(0, np.nan)
    possession = frame["possesion"].replace(0, np.nan)
    for column in COUNT_METRICS:
        out[column + "_adjusted_per90"] = (frame[column] / possession) * 90 / minutes
    for column in RATE_METRICS:
        out[column] = frame[column]
    return out.fillna(0)


##############################################################################
# Season table
# ----------------------------


def load_events():
    with open(WYSCOUT_DIR / "events" / "events_England.json", encoding="utf-8") as f:
        train_raw = pd.DataFrame(json.load(f))
    train = train_raw.loc[
        train_raw["positions"].apply(lambda p: isinstance(p, list) and len(p) == 2)
    ].copy()
    train = add_tag_sets(train)
    train_raw = add_tag_sets(train_raw)
    parts = []
    for _, match_df in train.groupby("matchId", sort=False):
        parts.append(add_abs_time(match_df))
    train = pd.concat(parts, ignore_index=True)
    return train_raw, train


def build_player_summary():
    print("Loading Wyscout events...")
    train_raw, train = load_events()
    print("Fitting xG and aggregating metrics...")
    shots_xg = assign_shot_xg(train)
    npxg = player_npxg(shots_xg)

    long_df, regain_df = long_balls_and_regains(train)
    xa = xg_assisted(train, shots_xg)

    players = train["playerId"].unique()
    summary = pd.DataFrame(players, columns=["playerId"])
    for block in (
        npxg,
        passing_stats(train),
        deep_progressions(train),
        receptions_in_box(train),
        footed_touches_in_box(train),
        box_crosses(train),
        turnovers(train),
        offsides(train_raw),
        won_duels(train),
        successful_dribbles(train),
        shots_and_touches(train),
        smart_passes(train),
        goals_assists_key_passes(train),
        defensive_actions(train),
        fouls_won(train),
        xa,
        long_df,
        regain_df,
        player_location_medians(train),
    ):
        summary = summary.merge(block, how="left", on=["playerId"])

    minutes_per_game, minutes, primary_team = load_minutes()
    player_df, teams_df = load_players_and_teams()
    summary = minutes.merge(summary, how="left", on=["playerId"])
    summary = summary.merge(primary_team, how="left", on=["playerId"])
    summary = summary.merge(
        player_df[["playerId", "shortName", "roleName"]],
        how="inner",
        on=["playerId"],
    )
    summary = summary.merge(teams_df[["teamId", "teamName"]], how="left", on=["teamId"])
    summary = summary.fillna(0)
    summary = summary.loc[
        (summary["minutesPlayed"] > MIN_MINUTES) & (summary["roleName"] != "Goalkeeper")
    ].copy()

    cuts = role_spatial_cuts(summary)
    summary["position_group"] = [
        classify_position(role, width, height, cuts)
        for role, width, height in zip(
            summary["roleName"], summary["loc_width"], summary["loc_x"]
        )
    ]
    summary = summary.loc[summary["position_group"].notna()].copy()

    if "air_duels_won" in summary.columns and "aerial_wins" in summary.columns:
        summary["air_duels_won"] = summary[["air_duels_won", "aerial_wins"]].max(axis=1)

    summary["shot_touch_pct"] = np.where(
        summary["touches"] > 0,
        100 * summary["n_shots_all"] / summary["touches"],
        0,
    )

    print("Calculating on-pitch possession...")
    percentage_df = possession_share(train, minutes_per_game, set(summary["playerId"]))
    summary = summary.merge(percentage_df, how="left", on=["playerId"])
    summary["possesion"] = summary["possesion"].replace(0, np.nan).fillna(
        summary["possesion"].median()
    )
    return add_display_metrics(summary)


def load_or_build_summary(force=False):
    global _SUMMARY_CACHE
    if _SUMMARY_CACHE is not None and not force:
        return _SUMMARY_CACHE
    if CACHE_PATH.exists() and not force:
        _SUMMARY_CACHE = pd.read_pickle(CACHE_PATH)
        return _SUMMARY_CACHE
    summary = build_player_summary()
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    summary.to_pickle(CACHE_PATH)
    _SUMMARY_CACHE = summary
    print(f"Cached season table: {CACHE_PATH}")
    return _SUMMARY_CACHE


##############################################################################
# Radar helper
# ----------------------------


def metric_values_and_percentiles(player_row, reference, columns, invert_cols):
    values = [round(float(player_row[column].iloc[0]), 2) for column in columns]
    percentiles = []
    for column in columns:
        pct = int(stats.percentileofscore(reference[column], player_row[column].iloc[0]))
        if column in invert_cols:
            pct = 100 - pct
        percentiles.append(int(np.clip(pct, 0, 100)))
    return values, percentiles


RIDGE_FILL = "#2E6EA6"
RIDGE_LINE = "#1F4E79"
PCTL_COLOR = "#E07A2F"


def _is_rate_column(column):
    return column.endswith("_pct") or column in {"xg_per_shot"}


def _kde_ys(sample, xs):
    sample = np.asarray(sample, dtype=float)
    sample = sample[np.isfinite(sample)]
    if len(sample) < 4 or np.nanstd(sample) < 1e-9:
        return np.zeros_like(xs)
    try:
        return stats.gaussian_kde(sample)(xs)
    except (np.linalg.LinAlgError, ValueError):
        return np.zeros_like(xs)


def _draw_ridge(ax, sample, player_val, percentile, name, invert, column):
    sample = np.asarray(sample, dtype=float)
    sample = sample[np.isfinite(sample)]
    if len(sample) == 0:
        sample = np.array([0.0, player_val])
    xmin = 0.0 if float(np.nanmin(sample)) >= -1e-9 else float(np.nanmin(sample))
    xmax = float(np.nanpercentile(sample, 99.5))
    xmax = max(xmax, float(player_val), 1e-6)
    if _is_rate_column(column) or "%" in name:
        xmin, xmax = 0.0, max(xmax, 100.0) if xmax > 40 else xmax
    if xmax <= xmin:
        xmax = xmin + 1.0

    xs = np.linspace(xmin, xmax, 250)
    ys = _kde_ys(sample, xs)
    ymax = float(ys.max()) if ys.max() > 0 else 1.0
    mask = xs >= player_val if invert else xs <= player_val
    ax.fill_between(xs, ys, color="#D8D8D8", linewidth=0, zorder=1)
    ax.fill_between(xs, ys, where=mask, interpolate=True, color=RIDGE_FILL, linewidth=0, zorder=2)
    ax.plot(xs, ys, color=RIDGE_LINE, lw=1.1, zorder=3)
    ax.plot(player_val, 0.0, marker="^", ms=7, color=RIDGE_FILL, zorder=5, clip_on=False)
    if invert:
        ax.set_xlim(xmax, xmin)
    else:
        ax.set_xlim(xmin, xmax)
    ax.set_ylim(0, ymax * 1.25)
    ax.set_yticks([])
    ax.set_ylabel("")
    ax.text(
        -0.04, 0.5, name, transform=ax.transAxes,
        fontsize=8, ha="right", va="center", clip_on=False, color="#222222",
    )
    ax.tick_params(axis="x", labelsize=6.5, length=2, pad=1)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.set_xticks([xmin, xmax])
    ax.text(
        1.02, 0.62, f"{player_val:.2f}", transform=ax.transAxes,
        color=PCTL_COLOR, fontsize=9, fontweight="bold", va="center", clip_on=False,
    )
    ax.text(
        1.02, 0.18, f"P{int(percentile)}", transform=ax.transAxes,
        color=PCTL_COLOR, fontsize=8, va="center", clip_on=False,
    )


def plot_radar(
    percentiles,
    params,
    slice_colors,
    title,
    subtitle,
    outfile,
    *,
    values,
    columns,
    invert,
    peers,
):
    n = len(params)
    fig = plt.figure(figsize=(17.2, max(11.0, 0.68 * n + 2.4)), facecolor="white")
    outer = fig.add_gridspec(
        1, 2, width_ratios=[1.05, 1.0], wspace=0.28,
        left=0.03, right=0.90, top=0.90, bottom=0.06,
    )
    left = outer[0].subgridspec(3, 1, height_ratios=[0.08, 0.84, 0.08])
    ax_pizza = fig.add_subplot(left[1], projection="polar")
    right = outer[1].subgridspec(n, 1, hspace=1.05)
    baker = PyPizza(
        params=params,
        min_range=None,
        max_range=None,
        straight_line_color="#000000",
        straight_line_lw=1,
        last_circle_lw=1,
        other_circle_lw=1,
        other_circle_ls="-.",
    )
    text_colors = ["white"] * len(params)
    baker.make_pizza(
        percentiles,
        ax=ax_pizza,
        param_location=100,
        slice_colors=slice_colors,
        value_colors=text_colors,
        value_bck_colors=slice_colors,
        kwargs_slices=dict(
            facecolor="cornflowerblue", edgecolor="#000000",
            zorder=2, linewidth=1,
        ),
        kwargs_params=dict(color="#000000", fontsize=7, va="center"),
        kwargs_values=dict(
            color="#000000",
            fontsize=10,
            bbox=dict(
                edgecolor="#000000",
                facecolor="cornflowerblue",
                boxstyle="round,pad=0.2",
                lw=1,
            ),
        ),
    )
    fig.text(0.28, 0.965, title, size=15, ha="center", color="#1a365d", fontweight="bold")
    fig.text(0.28, 0.935, subtitle, size=11, ha="center", color="#4A4A4A")
    fig.text(0.72, 0.965, "Radar and distributions", size=13, ha="center", color="#4A4A4A")

    for i, (column, name, value, pct) in enumerate(zip(columns, params, values, percentiles)):
        ax = fig.add_subplot(right[i])
        _draw_ridge(
            ax,
            peers[column],
            float(value),
            pct,
            name,
            invert=column in invert,
            column=column,
        )
    outfile.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(outfile, dpi=150, bbox_inches="tight")
    plt.close(fig)


def safe_filename(name):
    return name.replace(" ", "_").replace(".", "")


def resolve_player(summary, player_name):
    name = player_name.strip()
    exact = summary.loc[summary["shortName"] == name]
    if len(exact) == 1:
        return exact
    if len(exact) > 1:
        raise ValueError(f"Multiple players named {name!r}.")
    lowered = name.lower()
    ci = summary.loc[summary["shortName"].str.lower() == lowered]
    if len(ci) == 1:
        return ci
    contains = summary.loc[summary["shortName"].str.lower().str.contains(lowered, regex=False)]
    if len(contains) == 1:
        return contains
    if len(contains) > 1:
        candidates = ", ".join(sorted(contains["shortName"].unique()))
        raise ValueError(f"Ambiguous name {name!r}. Candidates: {candidates}")
    sample = ", ".join(sorted(summary["shortName"].unique())[:12])
    raise ValueError(f"Player not found: {name!r}. Examples: {sample}...")


def create_radar(player_name, *, output_dir=None, force_rebuild=False):
    """Build a position-specific radar for ``player_name`` (Wyscout shortName)."""
    summary = load_or_build_summary(force=force_rebuild)
    player = resolve_player(summary, player_name)
    position = player["position_group"].iloc[0]
    profile = POSITION_PROFILES[position]
    peers = summary.loc[summary["position_group"] == position]
    values, percentiles = metric_values_and_percentiles(
        player, peers, profile["columns"], profile["invert"]
    )
    team = player["teamName"].iloc[0] if pd.notna(player["teamName"].iloc[0]) else ""
    label = POSITION_LABELS[position]
    name = player["shortName"].iloc[0]
    out_root = pathlib.Path(output_dir) if output_dir else OUTPUT_DIR
    outfile = out_root / "radar_by_position" / position / f"{safe_filename(name)}.png"
    plot_radar(
        percentiles,
        profile["names"],
        profile["colors"],
        f"{name} per 90 - {team}",
        f"Percentile rank vs PL {label} | Season 2017-18",
        outfile,
        values=values,
        columns=profile["columns"],
        invert=profile["invert"],
        peers=peers,
    )
    print(f"Saved radar for {name} ({position}) -> {outfile}")
    return outfile


def main(argv=None):
    parser = argparse.ArgumentParser(description="Position-specific Wyscout radar plots.")
    parser.add_argument(
        "--player",
        action="append",
        dest="players",
        help="Wyscout shortName. Repeat for multiple players.",
    )
    parser.add_argument(
        "--rebuild-cache",
        action="store_true",
        help="Recompute season metrics even if a cache file exists.",
    )
    args = parser.parse_args(argv)
    if not args.players:
        parser.error("Pass at least one --player")
    if args.rebuild_cache:
        load_or_build_summary(force=True)
    for name in args.players:
        create_radar(name)


if __name__ == "__main__":
    main()
