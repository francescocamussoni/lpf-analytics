"""Radars de jugadores de Rosario Central (torneo 2026).

Un PNG por jugador de campo con ≥400 minutos en el club. La API no escribe
disco; este script llama ``savefig``.

  python examples/player_radar/rosario_central_2026.py
"""

from __future__ import annotations

from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.analysis.player_radar import PlayerRadarAnalyzer
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.viz.player_radar import plot_from_stats

TORNEO = "liga-profesional-argentina-2026"
EQUIPO = "rosario-central"
_HERE = Path(__file__).resolve().parent
OUTPUT_DIR = _HERE.parent / "output" / TORNEO / "player_radar"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    loader = DataLoader.get_instance()
    matches = loader.find_matches(TORNEO, EQUIPO)
    if not matches:
        raise SystemExit(
            f"Sin partidos para {EQUIPO} en {TORNEO}. "
            "Revisá LPF_DATA_ROOT o ./data."
        )

    coverage = loader.summarize_coverage(torneo=TORNEO, equipo=EQUIPO)
    print(f"Cargando {TORNEO} (una pasada) ...", flush=True)
    rows = PlayerRadarAnalyzer().eligible_for_club(
        equipo=EQUIPO,
        torneo=TORNEO,
        coverage=coverage,
    )
    if not rows:
        raise SystemExit(
            f"Ningún jugador de {EQUIPO} llega a 400 minutos de campo en {TORNEO}."
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{len(rows)} jugadores -> {OUTPUT_DIR}")

    for stats in rows:
        stem = slugify_team_name(stats["jugador_name"])
        group_dir = OUTPUT_DIR / stats["position_group"]
        group_dir.mkdir(parents=True, exist_ok=True)
        destination = group_dir / f"{stem}.png"
        print(
            f"  {stats['jugador_name']} "
            f"({stats['position_label']}, {stats['minutes']:.0f} min) ...",
            end=" ",
            flush=True,
        )
        figure = plot_from_stats(stats)
        try:
            figure.savefig(destination, dpi=150, bbox_inches="tight")
        finally:
            plt.close(figure)
        print(destination.relative_to(OUTPUT_DIR).as_posix())

    print(f"listo: {len(rows)} radars")


if __name__ == "__main__":
    main()
