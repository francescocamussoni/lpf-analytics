"""Heatmaps de pases y de pases de peligro, Rosario Central, torneo 2026.

Un PNG por cruce en cada carpeta. La API no escribe disco; este script llama
``savefig``.

  python examples/pass_heatmap/rosario_central_2026.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf.analytics
from lpf.analytics.data.loader import DataLoader

TORNEO = "liga-profesional-argentina-2026"
EQUIPO = "rosario-central"
_HERE = Path(__file__).resolve().parent
_OUTPUT_ROOT = _HERE.parent / "output" / TORNEO
PASSES_DIR = _OUTPUT_ROOT / "pass_heatmap"
DANGER_DIR = _OUTPUT_ROOT / "danger_pass_heatmap"


def _save(result: dict, destination: Path) -> None:
    try:
        result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
    finally:
        plt.close(result["figure"])


def main() -> None:
    loader = DataLoader.get_instance()
    matches = loader.find_matches(TORNEO, EQUIPO)
    if not matches:
        raise SystemExit(
            f"Sin partidos para {EQUIPO} en {TORNEO}. "
            "Revisá LPF_DATA_ROOT o ./data."
        )

    PASSES_DIR.mkdir(parents=True, exist_ok=True)
    DANGER_DIR.mkdir(parents=True, exist_ok=True)
    ordered = sorted(matches, key=lambda meta: (meta.kickoff_date, meta.rival))
    print(f"{len(ordered)} partidos -> {PASSES_DIR}")
    print(f"{len(ordered)} partidos -> {DANGER_DIR}")

    written = 0
    skipped = 0
    for meta in ordered:
        rival = meta.opponent_of(EQUIPO)
        fecha = meta.kickoff_date
        stem = f"{EQUIPO}_vs_{rival}_{fecha}.png"
        print(f"  {fecha} vs {rival} ...", end=" ", flush=True)
        try:
            passes = lpf.analytics.plot_pass_heatmap(
                EQUIPO,
                torneo=TORNEO,
                rival=rival,
                fecha=fecha,
                jugadores=False,
            )
            danger = lpf.analytics.plot_danger_pass_heatmap(
                EQUIPO,
                torneo=TORNEO,
                rival=rival,
                fecha=fecha,
                jugadores=False,
            )
        except (FileNotFoundError, ValueError) as exc:
            skipped += 1
            print(f"omitido ({exc})")
            continue
        _save(passes, PASSES_DIR / stem)
        _save(danger, DANGER_DIR / stem)
        written += 1
        print(
            f"{stem} "
            f"({passes['total_passes']} pases, "
            f"{danger['total_passes']} de peligro)"
        )

    print(f"listo: {written} cruces, {skipped} partidos omitidos")


if __name__ == "__main__":
    main()
