"""Expected-threat figures. They draw a frozen surface and do not refit it.

Adaptation Notes
----------------
Surface scale runs from the pitch background to ``#3DDC97``. Attack is to
the right. Labels use three decimals. See ``docs/expected_threat.md``.
"""

from __future__ import annotations

from lpf.analytics.models.xt import (
    BINS_X,
    BINS_Y,
    CELL_X,
    CELL_Y,
    PITCH_X,
    PITCH_Y,
    ThreatSurface,
    format_published,
)
from lpf.analytics.types import XTBarsResultDict, XTSurfaceResultDict
from lpf.analytics.viz.style import (
    FONT_FAMILY,
    FOOTER_SIZE,
    LEAGUE_NAME,
    PITCH_BACKGROUND,
    XT_BINS_X,
    XT_BINS_Y,
    XT_RATING_BAR,
    XT_SURFACE_GREEN,
    XT_ZERO,
    format_heatmap_grid,
    format_matches_aggregated,
)


def _reject_named(selectors: dict[str, str | None]) -> None:
    present = [name for name, value in selectors.items() if value]
    if present:
        joined = ", ".join(present)
        raise ValueError(
            f"expected-threat figure does not accept {joined} (scope / alcance)"
        )


def plot_xt_surface(
    surface: ThreatSurface,
    *,
    anio: int | None = None,
    equipo: str | None = None,
    partido: str | None = None,
    torneo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> XTSurfaceResultDict:
    """Draw the 16×12 surface. Attack is to the right. Does not write a PNG.

    ``anio`` labels the figure with the year, the same scope the other plots
    take. The grid stays the frozen surface; this does not refit.
    """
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
    import matplotlib.patheffects as pe
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap

    from lpf.analytics.viz.pitch import make_pitch

    pitch = make_pitch(line_zorder=2)
    fig, ax = pitch.draw(figsize=(12, 8))
    fig.set_facecolor(PITCH_BACKGROUND)
    xs = np.linspace(0.0, PITCH_X, BINS_X + 1)
    ys = np.linspace(0.0, PITCH_Y, BINS_Y + 1)
    grid = np.zeros((BINS_Y, BINS_X), dtype=float)
    for index, value in enumerate(surface.xt):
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
        vmax=max(surface.xt) or 1.0,
        zorder=1,
    )
    mesh.set_gid("xt-surface")
    for ix in range(BINS_X):
        for iy in range(BINS_Y):
            label = ax.text(
                (ix + 0.5) * CELL_X,
                (iy + 0.5) * CELL_Y,
                format_published(surface.xt[ix * BINS_Y + iy]),
                ha="center",
                va="center",
                fontsize=9,
                color=XT_ZERO,
                zorder=3,
                fontfamily=FONT_FAMILY,
                path_effects=[pe.withStroke(linewidth=2, foreground="black")],
            )
            label.set_gid("xt-cell")
    footer_parts = [
        LEAGUE_NAME,
        format_matches_aggregated(surface.n_matches),
        format_heatmap_grid(XT_BINS_X, XT_BINS_Y),
    ]
    if anio is not None:
        footer_parts.insert(1, str(anio))
    footer = "  ·  ".join(footer_parts)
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
        "n_matches": surface.n_matches,
        "n_labels": BINS_X * BINS_Y,
    }


def plot_xt_bars(
    surface: ThreatSurface,
    *,
    anio: int,
    torneo: str,
    jugador: str | None = None,
    credit: str = "added",
    equipo: str | None = None,
    partido: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> XTBarsResultDict:
    """Draw one bar per rating row. Does not refit and does not write a PNG."""
    from matplotlib import pyplot as plt

    from lpf.analytics.analysis.xt_rating import analyze_xt_rating

    table = analyze_xt_rating(
        surface,
        anio=anio,
        torneo=torneo,
        jugador=jugador,
        credit=credit,
        equipo=equipo,
        partido=partido,
        rival=rival,
        fecha=fecha,
    )
    rows = table["rows"]
    fig, ax = plt.subplots(figsize=(10, max(3.5, 0.45 * max(len(rows), 1))))
    fig.set_facecolor(PITCH_BACKGROUND)
    ax.set_facecolor(PITCH_BACKGROUND)
    positions = list(range(len(rows)))
    ax.barh(
        positions,
        [row["rating"] for row in rows],
        color=XT_RATING_BAR,
    )
    ax.set_yticks(positions, [row["jugador_name"] for row in rows])
    ax.set_xlabel("Amenaza por 90, ajustada por posesión", color=XT_ZERO, fontfamily=FONT_FAMILY)
    ax.tick_params(colors=XT_ZERO)
    for spine in ax.spines.values():
        spine.set_color(XT_ZERO)
    labels: list[str] = []
    for index, row in enumerate(rows):
        label = ax.text(
            row["rating"],
            index,
            row["rating_published"],
            va="center",
            ha="left",
            color=XT_ZERO,
            fontsize=9,
            fontfamily=FONT_FAMILY,
        )
        label.set_gid("xt-bar")
        labels.append(row["rating_published"])
    scope = f"{torneo}  ·  {equipo}" if equipo else torneo
    footer = (
        f"{scope}  ·  amenaza ajustada por posesión por 90"
        f"  ·  más de 400 minutos  ·  {table['n_players']} jugadores"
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
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return {
        "figure": fig,
        "torneo": torneo,
        "n_players": table["n_players"],
        "footer": footer,
        "labels": labels,
    }
