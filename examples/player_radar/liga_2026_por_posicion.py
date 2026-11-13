"""Radars de toda la liga 2026, ranking por área del polígono en cada posición.

Una pasada del torneo. CSV de ranking por grupo posicional; PNG por jugador
(≥400 minutos de campo). El área usa los mismos radios que la figura.

  python examples/player_radar/liga_2026_por_posicion.py
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.analysis.player_radar import POSITION_LABELS, PlayerRadarAnalyzer
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.naming import display_name_from_slug
from lpf.analytics.types import PlayerRadarStatsDict
from lpf.analytics.viz.player_radar import plot_from_stats, radar_polygon_area

ANIO = 2026
TORNEO = "apertura"
SAVE_PLOTS = True
_HERE = Path(__file__).resolve().parent
OUTPUT_DIR = _HERE.parent / "output" / TORNEO / "player_radar"
RANKING_DIR = OUTPUT_DIR / "ranking"
GROUP_ORDER = tuple(POSITION_LABELS)


def _mean_percentile(stats: PlayerRadarStatsDict) -> float:
    axes = stats["axes"]
    if not axes:
        return 0.0
    return sum(int(axis["percentile"]) for axis in axes) / len(axes)


def _write_ranking_csv(path: Path, ranked: list[tuple[float, PlayerRadarStatsDict]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "rank",
                "jugador",
                "equipo",
                "equipo_slug",
                "position_group",
                "minutes",
                "nineties",
                "appearances",
                "area",
                "mean_percentile",
                "cohort_size",
            ]
        )
        for rank, (area, stats) in enumerate(ranked, start=1):
            writer.writerow(
                [
                    rank,
                    stats["jugador_name"],
                    display_name_from_slug(stats["equipo"]),
                    stats["equipo"],
                    stats["position_group"],
                    f"{stats['minutes']:.1f}",
                    f"{stats['nineties']:.2f}",
                    stats["appearances"],
                    f"{area:.5f}",
                    f"{_mean_percentile(stats):.1f}",
                    stats["cohort_size"],
                ]
            )


def _print_group(group: str, ranked: list[tuple[float, PlayerRadarStatsDict]]) -> None:
    label = POSITION_LABELS[group]
    print(f"\n=== {label} (n={len(ranked)}) ===")
    print(f"{'#':>3}  {'área':>8}  {'P%':>5}  {'90s':>5}  jugador")
    for rank, (area, stats) in enumerate(ranked, start=1):
        print(
            f"{rank:3d}  {area:8.4f}  {_mean_percentile(stats):5.1f}  "
            f"{stats['nineties']:5.1f}  {stats['jugador_name']} "
            f"({display_name_from_slug(stats['equipo'])})"
        )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    loader = DataLoader.get_instance()
    matches = loader.find_matches(anio=str(ANIO), torneo=TORNEO)
    if not matches:
        raise SystemExit(
            f"Sin partidos para {TORNEO}. Revisá LPF_DATA_ROOT o ./data."
        )

    coverage = loader.summarize_coverage(anio=str(ANIO), torneo=TORNEO)
    print(f"Cargando {TORNEO} (una pasada) ...", flush=True)
    rows = PlayerRadarAnalyzer().eligible_for_tournament(
        anio=ANIO,
        torneo=TORNEO,
        coverage=coverage,
    )
    if not rows:
        raise SystemExit(
            f"Ningún jugador llega a 400 minutos de campo en {TORNEO}."
        )

    by_group: dict[str, list[tuple[float, PlayerRadarStatsDict]]] = defaultdict(list)
    for stats in rows:
        area = radar_polygon_area(stats["axes"])
        by_group[stats["position_group"]].append((area, stats))

    RANKING_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{len(rows)} jugadores elegibles -> {OUTPUT_DIR}")

    for group in GROUP_ORDER:
        ranked = by_group.get(group, [])
        ranked.sort(key=lambda item: item[0], reverse=True)
        if not ranked:
            continue
        _print_group(group, ranked)
        _write_ranking_csv(RANKING_DIR / f"{group}.csv", ranked)

    if not SAVE_PLOTS:
        print(f"listo: ranking en {RANKING_DIR.as_posix()} (sin PNG)")
        return

    print("\nGuardando PNG ...", flush=True)
    saved = 0
    for group in GROUP_ORDER:
        ranked = by_group.get(group, [])
        if not ranked:
            continue
        group_dir = OUTPUT_DIR / group
        group_dir.mkdir(parents=True, exist_ok=True)
        for area, stats in ranked:
            stem = slugify_team_name(stats["jugador_name"])
            destination = group_dir / f"{stem}--{stats['equipo']}.png"
            print(
                f"  {stats['jugador_name']} "
                f"({POSITION_LABELS[group]}, {stats['minutes']:.0f} min, área {area:.3f}) ...",
                end=" ",
                flush=True,
            )
            figure = plot_from_stats(stats)
            try:
                figure.savefig(destination, dpi=150, bbox_inches="tight")
            finally:
                plt.close(figure)
            print(destination.relative_to(OUTPUT_DIR).as_posix())
            saved += 1

    print(f"listo: {saved} radars, ranking en {RANKING_DIR.as_posix()}")


if __name__ == "__main__":
    main()
