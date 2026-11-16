"""Arma la página del xG: entrena el modelo completo y la base, y escribe los SVG.

Se corre desde la raíz del repo, con el data root ya resuelto (./data o LPF_DATA_ROOT).
No guarda un xg.joblib.
"""

from __future__ import annotations

import base64
import html
import json
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Arc, Circle, Rectangle
from sklearn.compose import ColumnTransformer
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.calibration import calibration_curve
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline

from lpf.analytics.analysis.xg_model import (
    FEATURE_COLUMNS,
    collect_shot_frame,
    fit_training_frame,
    make_classifier,
)
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.models.pitch import GOAL_X, GOAL_Y
from lpf.analytics.models.xg import goal_bearing_degrees, goal_opening_degrees

ROOT = Path(__file__).resolve().parent
FIG = ROOT / "figuras"
RANDOM_STATE = 42
GOAL_WIDTH_M = 7.32
EXAMPLE_X = 90.0
EXAMPLE_Y = 24.0

PAPER = "#ffffff"
INK = "#071833"
BLUE = "#0b3d91"
GOLD = "#f2c200"
GOLD_LINE = "#a67c00"
MUTED = "#5c6b80"
GRID = "#e6edf5"
CARD = "#ffffff"
MISS = "#c5d0dc"

LABELS = {
    "distance_m": "Distancia",
    "open_deg": "Abertura",
    "minute": "Minuto",
    "is_home": "Tira el local",
    "situation_penalty": "Penal",
    "situation_direct_free_kick": "Tiro libre directo",
    "situation_from_corner": "Tras un córner",
    "situation_set_piece": "Pelota parada",
    "situation_fast_break": "Contraataque",
    "situation_open_play": "Juego abierto",
    "body_part_detail_head": "Cabeza",
    "body_part_detail_left_foot": "Pie izquierdo",
    "body_part_detail_right_foot": "Pie derecho",
    "body_part_detail_other": "Otra parte del cuerpo",
    "last_action_pass": "Tras un pase",
    "last_action_cross": "Tras un centro",
    "last_action_head_pass": "Tras un pase de cabeza",
    "last_action_through_ball": "Tras un pase filtrado",
    "last_action_rebound": "Tras un rebote",
    "last_action_take_on": "Tras una gambeta",
    "last_action_aerial": "Tras un duelo aéreo",
    "last_action_ball_recovery": "Tras una recuperación",
    "last_action_ball_touch": "Tras un toque",
    "last_action_interception": "Tras una intercepción",
    "last_action_tackle": "Tras un quite",
    "last_action_clearance": "Tras un despeje",
    "last_action_foul": "Tras una falta",
    "last_action_other": "Tras otra acción",
}

SITUATION_ES = {
    "open_play": "juego abierto",
    "penalty": "penal",
    "direct_free_kick": "tiro libre directo",
    "from_corner": "un córner",
    "set_piece": "pelota parada",
    "fast_break": "contraataque",
}
BODY_ES = {
    "right_foot": "pie derecho",
    "left_foot": "pie izquierdo",
    "head": "cabeza",
    "other": "otra parte del cuerpo",
}
ACTION_ES = {
    "pass": "un pase",
    "cross": "un centro",
    "head_pass": "un pase de cabeza",
    "through_ball": "un pase filtrado",
    "rebound": "un rebote",
    "take_on": "una gambeta",
    "aerial": "un duelo aéreo",
    "ball_recovery": "una recuperación",
    "ball_touch": "un toque",
    "interception": "una intercepción",
    "tackle": "un quite",
    "clearance": "un despeje",
    "foul": "una falta",
    "other": "otra acción",
}


def entero(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def decimal(value: float, nd: int = 3) -> str:
    return f"{value:.{nd}f}".replace(".", ",")


def pct(value: float, nd: int = 1) -> str:
    return decimal(100 * value, nd) + "%"


def estilo() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.unicode_minus": False,
            "svg.fonttype": "path",
            "figure.facecolor": PAPER,
            "savefig.facecolor": PAPER,
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "axes.edgecolor": "#d5deea",
            "axes.linewidth": 0.7,
            "axes.titlesize": 13,
            "axes.labelsize": 10,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
        }
    )


def vestir(ax: plt.Axes) -> None:
    ax.set_facecolor(CARD)
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#d5deea")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def guardar(fig: plt.Figure, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, format="svg", bbox_inches="tight")
    plt.close(fig)


def baseline_pipeline(random_state: int, params: dict) -> Pipeline:
    """Distance and opening only, with the booster the full model already chose."""
    preprocessor = ColumnTransformer(
        transformers=[("num", "passthrough", ["distance_m", "open_deg"])]
    )
    return Pipeline(
        steps=[
            ("features", preprocessor),
            ("model", make_classifier(random_state, params)),
        ]
    )


def subtended_degrees(x: float, y: float) -> float:
    """Abertura del arco vista desde el tiro, en grados. Postes de 7,32 m."""
    dx = max(GOAL_X - x, 0.05)
    dy = y - GOAL_Y
    numerator = dx * GOAL_WIDTH_M
    denominator = dx**2 + dy**2 - (GOAL_WIDTH_M / 2) ** 2
    angle = math.atan2(numerator, denominator)
    if angle < 0:
        angle += math.pi
    return math.degrees(angle)


def nombre(raw: str) -> str:
    key = raw.split("__", 1)[-1]
    return LABELS.get(key, key.replace("_", " "))


def metricas(y: np.ndarray, proba: np.ndarray) -> dict[str, float]:
    return {
        "auc": float(roc_auc_score(y, proba)),
        "brier": float(brier_score_loss(y, proba)),
        "logloss": float(log_loss(y, proba)),
    }


def figura_geometria() -> dict[str, float]:
    sx, sy = EXAMPLE_X, EXAMPLE_Y
    dist = math.hypot(sx - GOAL_X, sy - GOAL_Y)
    bearing = goal_bearing_degrees(sx, sy)
    opened = subtended_degrees(sx, sy)
    post_lo = GOAL_Y - GOAL_WIDTH_M / 2
    post_hi = GOAL_Y + GOAL_WIDTH_M / 2

    fig, axes = plt.subplots(1, 2, figsize=(7.6, 4.5))
    specs = (
        (axes[0], "La orientación al centro, la que no quedó", "bearing"),
        (axes[1], "La abertura del arco, la que entra", "posts"),
    )
    for ax, title, kind in specs:
        ax.set_facecolor("#ffffff")
        ax.set_xlim(76, 108)
        ax.set_ylim(12, 56)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(title, color=INK, pad=10, fontsize=11)
        ax.add_patch(
            Rectangle((88.5, 13.84), 16.5, 40.32, fill=False, ec=BLUE, lw=0.9)
        )
        ax.add_patch(
            Rectangle((99.5, 24.84), 5.5, 18.32, fill=False, ec=BLUE, lw=0.9)
        )
        ax.plot([105, 105], [14, 54], color=BLUE, lw=1.0)
        ax.plot([105, 105], [post_lo, post_hi], color=GOLD, lw=4.5, solid_capstyle="butt")
        ax.plot([sx, GOAL_X], [sy, GOAL_Y], color=INK, lw=1.1, ls=(0, (3, 2)))
        ax.add_patch(Circle((sx, sy), 0.85, color=BLUE, zorder=4))
        ax.add_patch(Circle((GOAL_X, GOAL_Y), 0.45, color=INK, zorder=4))
        if kind == "bearing":
            ang = math.degrees(math.atan2(GOAL_Y - sy, GOAL_X - sx))
            ax.add_patch(
                Arc(
                    (sx, sy),
                    14,
                    14,
                    angle=0,
                    theta1=min(0, ang),
                    theta2=max(0, ang),
                    color=BLUE,
                    lw=1.8,
                )
            )
            ax.annotate(
                f"{bearing:.0f}°",
                (sx + 8.2, sy + 1.4),
                color=BLUE,
                fontsize=11,
            )
        else:
            ax.plot([sx, GOAL_X], [sy, post_lo], color=GOLD_LINE, lw=1.3)
            ax.plot([sx, GOAL_X], [sy, post_hi], color=GOLD_LINE, lw=1.3)
            a_lo = math.degrees(math.atan2(post_lo - sy, GOAL_X - sx))
            a_hi = math.degrees(math.atan2(post_hi - sy, GOAL_X - sx))
            ax.add_patch(
                Arc(
                    (sx, sy),
                    16,
                    16,
                    angle=0,
                    theta1=min(a_lo, a_hi),
                    theta2=max(a_lo, a_hi),
                    color=GOLD_LINE,
                    lw=1.8,
                )
            )
            ax.annotate(
                f"{opened:.0f}°",
                (sx + 8.6, sy + 4.2),
                color=GOLD_LINE,
                fontsize=11,
            )
        mid = ((sx + GOAL_X) / 2, (sy + GOAL_Y) / 2)
        ax.annotate(
            f"{dist:.0f} m",
            mid,
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            color=INK,
            fontsize=10,
        )
        ax.text(104.2, 11.2, "arco", ha="right", color=MUTED, fontsize=8)
    fig.tight_layout()
    guardar(fig, "geometria.svg")
    return {"dist": dist, "bearing": bearing, "opened": opened}


def figura_distribucion(frame: pd.DataFrame) -> dict[str, float]:
    goals = frame["goal"] == 1
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.8))
    panels = (
        (axes[0], "distance_m", "Distancia al arco (m)", (0, 42)),
        (axes[1], "open_deg", "Abertura del arco (grados)", (0, 100)),
    )
    for ax, column, xlabel, xlim in panels:
        vestir(ax)
        bins = 28
        ax.hist(
            frame.loc[~goals, column],
            bins=bins,
            range=xlim,
            density=True,
            color=MISS,
            label="No fue gol",
            zorder=2,
        )
        ax.hist(
            frame.loc[goals, column],
            bins=bins,
            range=xlim,
            density=True,
            histtype="step",
            linewidth=1.8,
            color=BLUE,
            label="Fue gol",
            zorder=3,
        )
        ax.set_xlim(*xlim)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Densidad")
    axes[0].legend(frameon=False, loc="upper right")
    fig.tight_layout()
    guardar(fig, "distribucion.svg")
    return {
        "dist_p50": float(frame["distance_m"].median()),
        "angle_p50": float(frame["open_deg"].median()),
        "dist_gol": float(frame.loc[goals, "distance_m"].median()),
        "angle_gol": float(frame.loc[goals, "open_deg"].median()),
    }


def figura_conversion(test: pd.DataFrame) -> None:
    edges = [0, 6, 10, 14, 18, 22, 28, 40, 80]
    labels = ["0–6", "6–10", "10–14", "14–18", "18–22", "22–28", "28–40", "40+"]
    cut = pd.cut(test["distance_m"], edges, right=False, labels=labels)
    grouped = (
        test.assign(tramo=cut)
        .groupby("tramo", observed=False)
        .agg(
            n=("goal", "size"),
            tasa=("goal", "mean"),
            completo=("p_full", "mean"),
            base=("p_base", "mean"),
        )
    )
    show = grouped[grouped["n"] >= 30]
    fig, ax = plt.subplots(figsize=(7.6, 4.0))
    vestir(ax)
    x = np.arange(len(show))
    ax.bar(x, show["tasa"], color=MISS, width=0.72, label="Tasa real de gol", zorder=2)
    ax.plot(
        x,
        show["completo"],
        color=BLUE,
        marker="o",
        lw=2.1,
        ms=5,
        label="xG medio, modelo completo",
        zorder=3,
    )
    ax.plot(
        x,
        show["base"],
        color=GOLD,
        marker="o",
        lw=2.1,
        ms=5,
        markeredgecolor=GOLD_LINE,
        label="xG medio, solo distancia y ángulo",
        zorder=3,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(
        [f"{idx}\n{entero(int(n))}" for idx, n in zip(show.index, show["n"])]
    )
    ax.set_ylabel("Probabilidad")
    ax.set_xlabel("Distancia (m) y cantidad de tiros del hold-out")
    ax.set_ylim(0, max(0.45, float(show[["tasa", "completo", "base"]].max().max()) * 1.18))
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    guardar(fig, "conversion.svg")


def figura_calibracion(y: np.ndarray, full: np.ndarray, base: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    vestir(ax)
    ax.grid(axis="both", color=GRID, linewidth=0.8)
    for proba, color, label, edge in (
        (full, BLUE, "Modelo completo", BLUE),
        (base, GOLD, "Solo distancia y abertura", GOLD_LINE),
    ):
        frac, mean = calibration_curve(y, proba, n_bins=8, strategy="quantile")
        ax.plot(mean, frac, color=color, marker="o", lw=2.1, ms=5.5, label=label, markeredgecolor=edge)
    limit = max(0.55, float(np.quantile(np.r_[full, base], 0.995)) * 1.05)
    ax.plot([0, limit], [0, limit], color=MUTED, lw=0.9, ls=(0, (3, 2)), label="Si estuviera calibrado")
    ax.set_xlim(0, limit)
    ax.set_ylim(0, limit)
    ax.set_xlabel("xG medio del grupo")
    ax.set_ylabel("Fracción que fue gol")
    ax.set_aspect("equal", adjustable="box")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    guardar(fig, "calibracion.svg")


PARAM_GROUPS = (
    ("Distancia", ("distance_m",)),
    ("Abertura", ("open_deg",)),
    ("Minuto", ("minute",)),
    ("Tira el local", ("is_home",)),
    ("Situación", tuple(key for key in LABELS if key.startswith("situation_"))),
    ("Parte del cuerpo", tuple(key for key in LABELS if key.startswith("body_part_detail_"))),
    ("Acción anterior", tuple(key for key in LABELS if key.startswith("last_action_"))),
)


def shap_en_probabilidad(model: Pipeline, frame: pd.DataFrame) -> tuple[list[str], np.ndarray, float]:
    """TreeSHAP on the probability scale. Each value is xG points for one shot."""
    import shap

    transformed = np.asarray(model.named_steps["features"].transform(frame))
    booster = model.named_steps["model"].get_booster()
    background_idx = np.linspace(0, len(transformed) - 1, num=min(200, len(transformed)), dtype=int)
    explainer = shap.TreeExplainer(
        booster,
        data=transformed[background_idx],
        model_output="probability",
        feature_perturbation="interventional",
    )
    values = np.asarray(explainer.shap_values(transformed))
    if values.ndim == 3:
        values = values[:, :, -1]
    names = [name.split("__", 1)[-1] for name in model.named_steps["features"].get_feature_names_out()]
    base = np.asarray(explainer.expected_value).ravel()[-1]
    return names, values, float(base)


def aportes_parametro(names: list[str], values: np.ndarray) -> list[tuple[str, float]]:
    table = pd.DataFrame(values, columns=names)
    rows: list[tuple[str, float]] = []
    for label, columns in PARAM_GROUPS:
        present = [column for column in columns if column in table.columns]
        rows.append((label, float(table[present].to_numpy().sum(axis=1).mean())))
    return rows


def aportes_activos(
    names: list[str],
    values: np.ndarray,
    transformed: np.ndarray,
    *,
    minimum: int = 30,
) -> pd.DataFrame:
    rows: list[dict[str, float | str | int]] = []
    prefixes = ("situation_", "body_part_detail_", "last_action_")
    for index, name in enumerate(names):
        if not name.startswith(prefixes):
            continue
        active = transformed[:, index] > 0.5
        count = int(active.sum())
        if count < minimum:
            continue
        rows.append(
            {
                "nombre": nombre(name),
                "aporte": float(values[active, index].mean()),
                "n": count,
            }
        )
    return pd.DataFrame(rows).sort_values("aporte")


def figura_shap_parametros(rows: list[tuple[str, float]]) -> None:
    labels = [label for label, _value in rows]
    aportes = [value for _label, value in rows]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    vestir(ax)
    colors = [BLUE if value >= 0 else GOLD_LINE for value in aportes]
    ax.barh(labels, aportes, color=colors, height=0.72)
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_xlabel("Aporte medio al xG, en puntos")
    fig.tight_layout()
    guardar(fig, "shap_parametros.svg")


def figura_shap_categorias(table: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.4, max(4.6, 0.32 * len(table) + 0.8)))
    vestir(ax)
    colors = [BLUE if value >= 0 else GOLD_LINE for value in table["aporte"]]
    ax.barh(table["nombre"], table["aporte"], color=colors, height=0.72)
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_xlabel("xG que suma cuando la categoría está activa")
    fig.tight_layout()
    guardar(fig, "shap_categorias.svg")


def figura_shap_continuos(
    distance: np.ndarray,
    distance_shap: np.ndarray,
    opening: np.ndarray,
    opening_shap: np.ndarray,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 4.0), sharey=True)
    panels = (
        (axes[0], distance, distance_shap, "Distancia (m)", BLUE),
        (axes[1], opening, opening_shap, "Abertura (grados)", GOLD_LINE),
    )
    for ax, values, shap_values, xlabel, color in panels:
        vestir(ax)
        cap = float(np.quantile(values, 0.99))
        shown = values <= cap
        ax.axhline(0, color=GRID, lw=1)
        ax.scatter(values[shown], shap_values[shown], s=8, c=color, alpha=0.25, linewidths=0)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Aporte al xG de ese tiro")
    fig.tight_layout()
    guardar(fig, "shap_continuos.svg")


def lectura_parametros(rows: list[tuple[str, float]]) -> str:
    mayor = max(rows, key=lambda item: abs(item[1]))
    return (
        "Esos promedios son chicos porque el mismo parámetro suma en unos tiros y resta en otros, "
        "y las dos cosas se cancelan. "
        f"El de mayor magnitud es {mayor[0].lower()}, {decimal(mayor[1], 3)} puntos. "
        "La suma de las siete barras con el valor base es el xG medio del test. "
        "Cuánto se mueve un tiro cuando el parámetro cambia está en los dos gráficos de abajo."
    )


def lectura_categorias(table: pd.DataFrame) -> str:
    ordered = table.sort_values("aporte", ascending=False)
    top = ordered.head(3)
    bottom = ordered.tail(1).iloc[0]
    altos = ", ".join(
        f"{row.nombre} ({decimal(float(row.aporte), 3)}, {entero(int(row.n))} tiros)"
        for row in top.itertuples()
    )
    return (
        f"Cuando están activas, las que más suman son {altos}. "
        f"La que más resta es {bottom.nombre} ({decimal(float(bottom.aporte), 3)})."
    )


def figura_perfiles(
    full: Pipeline,
    base: Pipeline,
    *,
    minute: float,
    is_home: int,
    last_action: str,
    distance: float,
    angle: float,
) -> dict[str, float]:
    distances = np.linspace(2, 40, 160)
    angles = np.linspace(0, 80, 160)
    common = {
        "minute": minute,
        "is_home": is_home,
        "situation": "open_play",
        "body_part_detail": "right_foot",
        "last_action": last_action,
    }
    by_distance = pd.DataFrame({"distance_m": distances, "open_deg": angle, **common})
    by_angle = pd.DataFrame({"distance_m": distance, "open_deg": angles, **common})
    p_dist_full = full.predict_proba(by_distance[list(FEATURE_COLUMNS)])[:, 1]
    p_dist_base = base.predict_proba(by_distance[["distance_m", "open_deg"]])[:, 1]
    p_ang_full = full.predict_proba(by_angle[list(FEATURE_COLUMNS)])[:, 1]
    p_ang_base = base.predict_proba(by_angle[["distance_m", "open_deg"]])[:, 1]

    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.9))
    series = (
        (
            axes[0],
            distances,
            p_dist_full,
            p_dist_base,
            distance,
            "Distancia (m)",
            f"Abertura fija en {angle:.0f}°",
        ),
        (
            axes[1],
            angles,
            p_ang_full,
            p_ang_base,
            angle,
            "Abertura (grados)",
            f"Distancia fija en {distance:.0f} m",
        ),
    )
    for ax, grid, p_full, p_base, mark, xlabel, title in series:
        vestir(ax)
        ax.plot(grid, p_full, color=BLUE, lw=2.2, label="Modelo completo")
        ax.plot(grid, p_base, color=GOLD, lw=2.2, label="Solo distancia y abertura")
        ax.axvline(mark, color=MUTED, lw=0.8, ls=(0, (3, 2)))
        ax.set_xlabel(xlabel)
        ax.set_ylabel("xG del tiro")
        ax.set_title(title, loc="left", color=INK, fontsize=11)
        top = max(float(np.max(p_full)), float(np.max(p_base)))
        ax.set_ylim(0, top * 1.18)
    axes[0].legend(frameon=False, loc="upper right")
    fig.tight_layout()
    guardar(fig, "perfiles.svg")

    def at(grid: np.ndarray, curve: np.ndarray, value: float) -> float:
        return float(np.interp(value, grid, curve))

    closer = max(2.0, distance - 6)
    wider = min(80.0, angle + 15)
    return {
        "p_dist_full": at(distances, p_dist_full, distance),
        "p_dist_base": at(distances, p_dist_base, distance),
        "p_closer_full": at(distances, p_dist_full, closer),
        "p_closer_base": at(distances, p_dist_base, closer),
        "closer": closer,
        "p_ang_full": at(angles, p_ang_full, angle),
        "p_ang_base": at(angles, p_ang_base, angle),
        "p_wider_full": at(angles, p_ang_full, wider),
        "p_wider_base": at(angles, p_ang_base, wider),
        "wider": wider,
    }


def tiro_tipico(train: pd.DataFrame) -> dict[str, float | int | str]:
    subset = train[(train["situation"] == "open_play") & (train["body_part_detail"] == "right_foot")]
    if subset.empty:
        subset = train
    last_action = str(subset["last_action"].mode().iloc[0])
    return {
        "minute": float(subset["minute"].median()),
        "is_home": int(subset["is_home"].mode().iloc[0]),
        "last_action": last_action,
        "distance": float(subset["distance_m"].median()),
        "angle": float(subset["open_deg"].median()),
        "n": int(len(subset)),
    }


def top_frase(full: pd.DataFrame) -> str:
    ordered = full.sort_values("share", ascending=False).head(3)
    parts = [f"{html.escape(row.nombre)} ({pct(row.share, 0)})" for row in ordered.itertuples()]
    return ", ".join(parts[:-1]) + " y " + parts[-1]


# Last 40 m of the 105×68 pitch, one cell per metre. Goal line is x = 105.
GRID_X_MIN = 65.0
GRID_Y_MIN = 0.0
GRID_STEP = 1.0
GRID_NX = 40
GRID_NY = 68
GRID_SCALE = 1000
SITUATION_ORDER = (
    "open_play",
    "fast_break",
    "set_piece",
    "from_corner",
    "direct_free_kick",
    "penalty",
)
BODY_ORDER = ("right_foot", "left_foot", "head", "other")
ACTION_ORDER = tuple(ACTION_ES)


def _etiquetas() -> dict[str, dict[str, str]]:
    """Dropdown copy. Keys stay split: ``other`` is a body part and an action."""
    situation = {
        "open_play": "Juego abierto",
        "fast_break": "Contraataque",
        "set_piece": "Pelota parada",
        "from_corner": "Tras un córner",
        "direct_free_kick": "Tiro libre",
        "penalty": "Penal",
    }
    body = {
        "right_foot": "Pie derecho",
        "left_foot": "Pie izquierdo",
        "head": "Cabeza",
        "other": "Otra parte",
    }
    action = {key: "Tras " + text for key, text in ACTION_ES.items()}
    return {"situation": situation, "body": body, "action": action}


def _abertura(xx: np.ndarray, yy: np.ndarray) -> np.ndarray:
    dx = np.maximum(GOAL_X - xx, 0.05)
    dy = yy - GOAL_Y
    angle = np.arctan2(dx * GOAL_WIDTH_M, dx**2 + dy**2 - (GOAL_WIDTH_M / 2) ** 2)
    angle = np.where(angle < 0, angle + np.pi, angle)
    return np.degrees(angle)


def escribir_grilla(model: Pipeline, minute: float, is_home: int) -> None:
    """Write ``grilla.js``: one xG surface per categorical combination.

    Minute and home/away stay at the typical shot. Each cell is the model
    probability at the cell centre, stored as little-endian thousandths.
    """
    encoder = model.named_steps["features"].named_transformers_["cat"]
    known = [set(map(str, level)) for level in encoder.categories_]
    situations = [name for name in SITUATION_ORDER if name in known[0]]
    bodies = [name for name in BODY_ORDER if name in known[1]]
    actions = [name for name in ACTION_ORDER if name in known[2]]
    if not situations or not bodies or not actions:
        raise SystemExit("El modelo no tiene categorías para la grilla.")

    xs = GRID_X_MIN + (np.arange(GRID_NX) + 0.5) * GRID_STEP
    ys = GRID_Y_MIN + (np.arange(GRID_NY) + 0.5) * GRID_STEP
    xx, yy = np.meshgrid(xs, ys, indexing="ij")
    for x_check, y_check in ((90.0, 34.0), (80.0, 10.0), (104.0, 50.0)):
        got = float(_abertura(np.array([x_check]), np.array([y_check]))[0])
        want = goal_opening_degrees(x_check, y_check)
        if abs(got - want) > 1e-6:
            raise SystemExit(f"La abertura de la grilla no coincide en ({x_check}, {y_check}).")

    n_cells = GRID_NX * GRID_NY
    distance = np.hypot(xx - GOAL_X, yy - GOAL_Y).ravel()
    opening = _abertura(xx, yy).ravel()
    n_situ = len(situations)
    n_body = len(bodies)
    n_action = len(actions)
    n_rows = n_situ * n_body * n_action * n_cells
    situ_index = np.repeat(np.arange(n_situ), n_body * n_action * n_cells)
    body_index = np.tile(np.repeat(np.arange(n_body), n_action * n_cells), n_situ)
    action_index = np.tile(np.repeat(np.arange(n_action), n_cells), n_situ * n_body)
    situ_names = np.array(situations, dtype=object)
    body_names = np.array(bodies, dtype=object)
    action_names = np.array(actions, dtype=object)
    frame = pd.DataFrame(
        {
            "distance_m": np.tile(distance, n_situ * n_body * n_action),
            "open_deg": np.tile(opening, n_situ * n_body * n_action),
            "minute": np.full(n_rows, minute),
            "is_home": np.full(n_rows, is_home, dtype=int),
            "situation": situ_names[situ_index],
            "body_part_detail": body_names[body_index],
            "last_action": action_names[action_index],
        }
    )
    proba = model.predict_proba(frame[list(FEATURE_COLUMNS)])[:, 1]
    packed = np.clip(np.rint(proba * GRID_SCALE), 0, 65535).astype("<u2")
    payload = {
        "x_min": GRID_X_MIN,
        "y_min": GRID_Y_MIN,
        "step": GRID_STEP,
        "nx": GRID_NX,
        "ny": GRID_NY,
        "scale": GRID_SCALE,
        "minute": minute,
        "is_home": is_home,
        "situations": situations,
        "bodies": bodies,
        "actions": actions,
        "labels": _etiquetas(),
        "grid": base64.b64encode(packed.tobytes()).decode("ascii"),
    }
    text = "window.GRILLA=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    (ROOT / "grilla.js").write_text(text, encoding="utf-8")


def armar_pagina(tokens: dict[str, str]) -> None:
    template = (ROOT / "plantilla.html").read_text(encoding="utf-8")
    page = template
    for key, value in tokens.items():
        slot = f"[[{key}]]"
        if slot not in page:
            raise SystemExit(f"La plantilla no tiene el hueco {slot}")
        page = page.replace(slot, value)
    leftover = sorted(set(re.findall(r"\[\[[A-Z0-9_]+\]\]", page)))
    if leftover:
        raise SystemExit(f"Quedaron huecos sin llenar: {', '.join(leftover)}")
    (ROOT / "index.html").write_text(page, encoding="utf-8")


def main() -> None:
    estilo()
    loader = DataLoader.get_instance()
    frame = collect_shot_frame(loader)
    if frame.empty:
        raise SystemExit("No hay tiros para entrenar.")

    labels = frame["goal"].to_numpy(dtype=int)
    groups = frame["match_id"].to_numpy()
    train_idx, test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_STATE).split(
            frame, labels, groups
        )
    )
    columns = list(FEATURE_COLUMNS)
    train = frame.iloc[train_idx]
    test = frame.iloc[test_idx].copy()

    full, search = fit_training_frame(
        train[columns],
        labels[train_idx],
        groups[train_idx],
        random_state=RANDOM_STATE,
    )
    base = baseline_pipeline(RANDOM_STATE, search["params"])
    base.fit(train[["distance_m", "open_deg"]], labels[train_idx])
    test["p_full"] = full.predict_proba(test[columns])[:, 1]
    test["p_base"] = base.predict_proba(test[["distance_m", "open_deg"]])[:, 1]
    y_test = labels[test_idx]
    m_full = metricas(y_test, test["p_full"].to_numpy())
    m_base = metricas(y_test, test["p_base"].to_numpy())

    shap_names, shap_values, shap_base = shap_en_probabilidad(full, test)
    transformed = np.asarray(full.named_steps["features"].transform(test))
    parametros = aportes_parametro(shap_names, shap_values)
    categorias = aportes_activos(shap_names, shap_values, transformed)
    figura_shap_parametros(parametros)
    figura_shap_categorias(categorias)
    name_index = {name: index for index, name in enumerate(shap_names)}
    figura_shap_continuos(
        test["distance_m"].to_numpy(dtype=float),
        shap_values[:, name_index["distance_m"]],
        test["open_deg"].to_numpy(dtype=float),
        shap_values[:, name_index["open_deg"]],
    )

    geo = figura_geometria()
    dist = figura_distribucion(frame)
    figura_conversion(test)
    figura_calibracion(y_test, test["p_full"].to_numpy(), test["p_base"].to_numpy())
    tipico = tiro_tipico(train)
    escribir_grilla(full, minute=float(tipico["minute"]), is_home=int(tipico["is_home"]))
    perfil = figura_perfiles(
        full,
        base,
        minute=float(tipico["minute"]),
        is_home=int(tipico["is_home"]),
        last_action=str(tipico["last_action"]),
        distance=float(tipico["distance"]),
        angle=float(tipico["angle"]),
    )

    local = "local" if int(tipico["is_home"]) == 1 else "visitante"
    mean_xg = float(test["p_full"].mean())

    tokens = {
        "N_SHOTS": entero(len(frame)),
        "N_GOALS": entero(int(labels.sum())),
        "N_MATCHES": entero(int(frame["match_id"].nunique())),
        "CONV": pct(float(labels.mean())),
        "N_TRAIN": entero(len(train_idx)),
        "N_TEST": entero(len(test_idx)),
        "N_TRAIN_GOALS": entero(int(labels[train_idx].sum())),
        "N_TEST_GOALS": entero(int(labels[test_idx].sum())),
        "AUC_FULL": decimal(m_full["auc"]),
        "AUC_BASE": decimal(m_base["auc"]),
        "BRIER_FULL": decimal(m_full["brier"]),
        "BRIER_BASE": decimal(m_base["brier"]),
        "LOGLOSS_FULL": decimal(m_full["logloss"]),
        "LOGLOSS_BASE": decimal(m_base["logloss"]),
        "DIST_P50": decimal(dist["dist_p50"], 1),
        "ANGLE_P50": decimal(dist["angle_p50"], 1),
        "DIST_GOL": decimal(dist["dist_gol"], 1),
        "ANGLE_GOL": decimal(dist["angle_gol"], 1),
        "EXAMPLE_DIST": decimal(geo["dist"], 1),
        "EXAMPLE_BEARING": decimal(geo["bearing"], 0),
        "EXAMPLE_OPENED": decimal(geo["opened"], 0),
        "SHAP_BASE": decimal(shap_base, 3),
        "SHAP_MEAN": decimal(mean_xg, 3),
        "LECTURA_PARAMETROS": lectura_parametros(parametros),
        "LECTURA_CATEGORIAS": lectura_categorias(categorias),
        "PROFILE_ACTION": html.escape(ACTION_ES.get(str(tipico["last_action"]), str(tipico["last_action"]))),
        "PROFILE_MINUTE": decimal(float(tipico["minute"]), 0),
        "PROFILE_SIDE": local,
        "PROFILE_DIST": decimal(float(tipico["distance"]), 1),
        "PROFILE_ANGLE": decimal(float(tipico["angle"]), 1),
        "PROFILE_N": entero(int(tipico["n"])),
        "P_TYPICAL_FULL": decimal(perfil["p_dist_full"], 3),
        "P_TYPICAL_BASE": decimal(perfil["p_dist_base"], 3),
        "P_CLOSER_FULL": decimal(perfil["p_closer_full"], 3),
        "P_CLOSER_BASE": decimal(perfil["p_closer_base"], 3),
        "CLOSER_DIST": decimal(perfil["closer"], 1),
        "P_WIDER_FULL": decimal(perfil["p_wider_full"], 3),
        "P_WIDER_BASE": decimal(perfil["p_wider_base"], 3),
        "WIDER_ANGLE": decimal(perfil["wider"], 0),
        "N_TREES": entero(int(search["params"]["n_estimators"])),
        "MAX_DEPTH": entero(int(search["params"]["max_depth"])),
        "LEARNING_RATE": decimal(float(search["params"]["learning_rate"]), 2),
    }
    payload = {
        "n_shots": len(frame),
        "n_goals": int(labels.sum()),
        "n_matches": int(frame["match_id"].nunique()),
        "metrics_full": m_full,
        "metrics_base": m_base,
        "geometry": geo,
        "profile": {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in {**tipico, **perfil}.items()},
        "shap_base": shap_base,
        "shap_mean": mean_xg,
        "shap_parameters": {label: value for label, value in parametros},
        "booster": search["params"],
        "search_brier": search["search_brier"],
        "n_trials": search["n_trials"],
    }
    (ROOT / "metricas.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    armar_pagina(tokens)
    print(
        f"Tiros {len(frame)}  AUC completo {m_full['auc']:.3f}  "
        f"base {m_base['auc']:.3f}  Brier {m_full['brier']:.4f} / {m_base['brier']:.4f}  "
        f"árboles {int(search['params']['n_estimators'])}  "
        f"profundidad {int(search['params']['max_depth'])}"
    )


def solo_grilla() -> None:
    """Fit the full model and write ``grilla.js``, without the page figures."""
    loader = DataLoader.get_instance()
    frame = collect_shot_frame(loader)
    if frame.empty:
        raise SystemExit("No hay tiros para entrenar.")
    labels = frame["goal"].to_numpy(dtype=int)
    groups = frame["match_id"].to_numpy()
    train_idx, _test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_STATE).split(
            frame, labels, groups
        )
    )
    train = frame.iloc[train_idx]
    full, _search = fit_training_frame(
        train[list(FEATURE_COLUMNS)],
        labels[train_idx],
        groups[train_idx],
        random_state=RANDOM_STATE,
    )
    tipico = tiro_tipico(train)
    escribir_grilla(full, minute=float(tipico["minute"]), is_home=int(tipico["is_home"]))
    print(
        f"grilla.js  minuto {float(tipico['minute']):.0f}  "
        f"local {int(tipico['is_home'])}"
    )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--grilla":
        solo_grilla()
    else:
        main()
