"""Expected-threat figures. They draw a frozen chain and do not solve it again.

Adaptation Notes
----------------
Surface scale runs from the pitch background to ``#3DDC97``, not a club
colour and not home/away or pass-outcome colours. Passes are arrows.
Shots are a diamond at the origin. Sign colours are ``#7DFFB3`` and
``#E070A0``; an exact zero uses the pitch line colour. See
``docs/expected_threat.md``.
"""

from __future__ import annotations

import json
from typing import Any

from lpf.analytics.analysis.xt_chain import strategy_for_chain
from lpf.analytics.analysis.xt_contribution import (
    player_contribution,
    team_ranking,
    valued_actions,
)
from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.models.xt import BINS_X, BINS_Y, CELL_X, CELL_Y, ThreatChain, format_published
from lpf.analytics.types import XTActionsResultDict, XTRankingPlotResultDict, XTSurfaceResultDict
from lpf.analytics.viz.shot_map import plot_x, plot_y
from lpf.analytics.viz.style import (
    COVERAGE_INCOMPLETE_LABEL,
    FONT_FAMILY,
    FOOTER_SIZE,
    LEAGUE_NAME,
    PITCH_BACKGROUND,
    RADAR_FACE,
    XT_BINS_X,
    XT_BINS_Y,
    XT_NEGATIVE,
    XT_POSITIVE,
    XT_SURFACE_GREEN,
    XT_ZERO,
    format_heatmap_grid,
    format_matches_aggregated,
)
from lpf.core.coverage import CoverageSummary


def _reject_named(selectors: dict[str, str | None]) -> None:
    present = [name for name, value in selectors.items() if value]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            f"expected-threat figure does not accept {joined} (scope / alcance)"
        )


def _sign_color(value: float) -> str:
    if value > 0:
        return XT_POSITIVE
    if value < 0:
        return XT_NEGATIVE
    return XT_ZERO


def _orient(x: float, y: float, venue: str | None) -> tuple[float, float]:
    if venue is None:
        return x, y
    return plot_x(x, venue=venue), plot_y(y, venue=venue)


def _venue_of(meta: Any, equipo: str) -> str:
    payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
    home = slugify_team_name(str(payload.get("home_team") or ""))
    return "home" if equipo == home else "away"


def _incomplete(coverage: CoverageSummary) -> bool:
    return (coverage.partial + coverage.missing + coverage.unknown) > 0


def plot_xt_surface(
    chain: ThreatChain,
    *,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> XTSurfaceResultDict:
    """Draw the 16×12 surface. Attack is to the right. Does not write a PNG."""
    _reject_named(
        {
            "equipo": equipo,
            "partido": partido,
            "torneo": torneo,
            "rival": rival,
            "fecha": fecha,
            "jugador": jugador,
        }
    )
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap

    from lpf.analytics.viz.pitch import make_pitch

    pitch = make_pitch()
    fig, ax = pitch.draw(figsize=(12, 8))
    fig.set_facecolor(PITCH_BACKGROUND)
    xs = np.linspace(0.0, 120.0, BINS_X + 1)
    ys = np.linspace(0.0, 80.0, BINS_Y + 1)
    grid = np.zeros((BINS_Y, BINS_X), dtype=float)
    for index, value in enumerate(chain.xt):
        ix, iy = divmod(index, BINS_Y)
        grid[iy, ix] = value
    cmap = LinearSegmentedColormap.from_list(
        "xt_surface",
        [PITCH_BACKGROUND, XT_SURFACE_GREEN],
    )
    mesh = ax.pcolormesh(
        xs,
        ys,
        grid,
        cmap=cmap,
        shading="flat",
        vmin=0.0,
        vmax=max(chain.xt) or 1.0,
        zorder=1,
    )
    mesh.set_gid("xt-surface")
    for ix in range(BINS_X):
        for iy in range(BINS_Y):
            label = ax.text(
                (ix + 0.5) * CELL_X,
                (iy + 0.5) * CELL_Y,
                format_published(chain.xt[ix * BINS_Y + iy]),
                ha="center",
                va="center",
                fontsize=5,
                color=XT_ZERO,
                zorder=3,
                fontfamily=FONT_FAMILY,
            )
            label.set_gid("xt-cell")
    footer = "  ·  ".join(
        [
            LEAGUE_NAME,
            format_matches_aggregated(chain.n_matches),
            format_heatmap_grid(XT_BINS_X, XT_BINS_Y),
        ]
    )
    fig.text(
        0.5,
        0.01,
        footer,
        ha="center",
        color=XT_ZERO,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    return {
        "figure": fig,
        "bins_x": XT_BINS_X,
        "bins_y": XT_BINS_Y,
        "n_matches": chain.n_matches,
        "n_labels": BINS_X * BINS_Y,
    }


def _resolve_action_scope(
    equipo: str,
    torneo: str,
    rival: str | None,
    fecha: str | None,
    jugador: str | None,
) -> tuple[list[Any], str | None, str | None]:
    if bool(rival) ^ bool(fecha):
        raise ValueError("rival and fecha must be provided together (scope / alcance)")
    loader = DataLoader.get_instance()
    loader.require_torneo(torneo)
    if rival and fecha:
        metas = loader.find_matches(
            season_slug=torneo,
            team=equipo,
            rival=rival,
            kickoff_date=fecha,
        )
        if len(metas) != 1:
            raise data_root_error(
                f"No single fixture for {equipo} vs {rival} on {fecha} in {torneo}"
            )
        return metas, metas[0].match_id, _venue_of(metas[0], equipo)
    if not jugador:
        raise ValueError(
            "plot_xt_actions tournament scope requires jugador (scope / alcance)"
        )
    metas = loader.find_matches(season_slug=torneo, team=equipo)
    if not metas:
        raise data_root_error(f"No matches for equipo '{equipo}' in torneo '{torneo}'")
    return metas, None, None


def plot_xt_actions(
    chain: ThreatChain,
    equipo: str,
    *,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
    xg_model: Any | None = None,
) -> XTActionsResultDict:
    """Draw valued passes as arrows and shots as diamonds. Does not refit."""
    from matplotlib.patches import FancyArrowPatch

    from lpf.analytics.viz.pitch import make_pitch

    metas, partido, venue = _resolve_action_scope(equipo, torneo, rival, fecha, jugador)
    loader = DataLoader.get_instance()
    strategy = strategy_for_chain(chain, xg_model)
    jugador_id: str | None = None
    jugador_name: str | None = None
    if jugador:
        row = player_contribution(
            chain,
            equipo,
            jugador,
            torneo=torneo,
            partido=partido,
            xg_model=xg_model,
        )
        published = row["total_published"] if partido else row["average_published"]
        jugador_id = row["jugador_id"]
        jugador_name = row["jugador_name"]
    else:
        table = team_ranking(
            chain,
            equipo,
            torneo=torneo,
            partido=partido,
            xg_model=xg_model,
        )
        published = format_published(sum(item["total"] for item in table["rows"]))

    drawn: list[Any] = []
    for meta in metas:
        events = loader.load_full_match_events(meta)
        this_team = loader.team_id_for_match(meta, equipo)
        for action in valued_actions(events, chain, match_id=meta.match_id, strategy=strategy):
            if action.team_id != this_team:
                continue
            if jugador_id is not None and action.player_id != jugador_id:
                continue
            drawn.append(action)

    pitch = make_pitch()
    fig, ax = pitch.draw(figsize=(12, 8))
    fig.set_facecolor(PITCH_BACKGROUND)
    n_passes = 0
    n_shots = 0
    for action in drawn:
        start = _orient(action.x, action.y, venue)
        color = _sign_color(action.contribution)
        if action.kind == "pass" and action.end_x is not None and action.end_y is not None:
            end = _orient(action.end_x, action.end_y, venue)
            patch = FancyArrowPatch(
                start,
                end,
                arrowstyle="-|>",
                color=color,
                mutation_scale=12,
                linewidth=1.4,
                zorder=4,
            )
            patch.set_gid("xt-pass")
            ax.add_patch(patch)
            n_passes += 1
        else:
            scatter = ax.scatter(
                [start[0]],
                [start[1]],
                marker="D",
                s=40,
                c=[color],
                zorder=5,
            )
            scatter.set_gid("xt-shot")
            n_shots += 1

    coverage = loader.summarize_coverage(
        equipo=equipo,
        torneo=torneo,
        partido=partido,
    )
    incomplete = _incomplete(coverage)
    footer = f"{LEAGUE_NAME}  ·  {published}"
    fig.text(
        0.5,
        0.01,
        footer,
        ha="center",
        color=XT_ZERO,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if incomplete:
        fig.text(
            0.5,
            0.04,
            COVERAGE_INCOMPLETE_LABEL,
            ha="center",
            color=XT_NEGATIVE,
            fontsize=FOOTER_SIZE,
            fontfamily=FONT_FAMILY,
        )
    return {
        "figure": fig,
        "scope": "match" if partido else "tournament",
        "footer": footer,
        "published": published,
        "coverage": coverage,
        "cobertura_incompleta": incomplete,
        "n_passes": n_passes,
        "n_shots": n_shots,
        "jugador_id": jugador_id,
        "jugador_name": jugador_name,
    }


def plot_xt_ranking(
    chain: ThreatChain,
    equipo: str,
    *,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    xg_model: Any | None = None,
) -> XTRankingPlotResultDict:
    """Horizontal bars of ``team_ranking``. Does not refit the chain."""
    _reject_named({"partido": partido, "jugador": jugador})
    if bool(rival) ^ bool(fecha):
        raise ValueError("rival and fecha must be provided together (scope / alcance)")

    match_id: str | None = None
    if rival and fecha:
        loader = DataLoader.get_instance()
        loader.require_torneo(torneo)
        metas = loader.find_matches(
            season_slug=torneo,
            team=equipo,
            rival=rival,
            kickoff_date=fecha,
        )
        if len(metas) != 1:
            raise data_root_error(
                f"No single fixture for {equipo} vs {rival} on {fecha} in {torneo}"
            )
        match_id = metas[0].match_id

    table = team_ranking(
        chain,
        equipo,
        torneo=torneo,
        partido=match_id,
        xg_model=xg_model,
    )
    import matplotlib.pyplot as plt

    rows = table["rows"]
    fig, ax = plt.subplots(figsize=(8, max(3.0, 0.38 * max(len(rows), 1))))
    fig.patch.set_facecolor(RADAR_FACE)
    ax.set_facecolor(RADAR_FACE)
    colors = [_sign_color(row["value"]) for row in rows]
    values = [row["value"] for row in rows]
    bars = ax.barh(range(len(rows)), values, color=colors)
    for bar, row in zip(bars, rows, strict=True):
        bar.set_gid(row["jugador_id"])
        ax.text(
            row["value"],
            bar.get_y() + bar.get_height() / 2,
            "  " + row["value_published"],
            va="center",
            ha="left",
            color=XT_ZERO,
            fontsize=9,
            fontfamily=FONT_FAMILY,
        )
    ax.set_yticks(
        range(len(rows)),
        [row["jugador_name"] for row in rows],
        color=XT_ZERO,
        fontfamily=FONT_FAMILY,
    )
    ax.invert_yaxis()
    ax.set_xlabel("Contribución", color=XT_ZERO, fontfamily=FONT_FAMILY)
    ax.tick_params(colors=XT_ZERO)
    for spine in ax.spines.values():
        spine.set_color(XT_ZERO)
    fig.text(
        0.5,
        0.01,
        f"{LEAGUE_NAME}  ·  {equipo}",
        ha="center",
        color=XT_ZERO,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    incomplete = _incomplete(table["coverage"])
    return {
        "figure": fig,
        "scope": table["scope"],
        "labels": [row["value_published"] for row in rows],
        "coverage": table["coverage"],
        "cobertura_incompleta": incomplete,
    }
