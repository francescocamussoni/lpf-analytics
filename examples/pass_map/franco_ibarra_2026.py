"""Mapas de pases de Franco Ibarra (Rosario Central, torneo 2026).

Un PNG por partido. La API no escribe disco; este script llama ``savefig``.

  python examples/pass_map/franco_ibarra_2026.py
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
JUGADOR = "Ibarra"
_HERE = Path(__file__).resolve().parent
OUTPUT_DIR = _HERE.parent / "output" / TORNEO / "passes_map" / "ibarra"


def main() -> None:
    loader = DataLoader.get_instance()
    matches = loader.find_matches(TORNEO, EQUIPO)
    if not matches:
        raise SystemExit(
            f"Sin partidos para {EQUIPO} en {TORNEO}. "
            "Revisá LPF_DATA_ROOT o ./data."
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ordered = sorted(matches, key=lambda meta: (meta.kickoff_date, meta.rival))
    print(f"{len(ordered)} partidos -> {OUTPUT_DIR}")

    written = 0
    skipped = 0
    for meta in ordered:
        rival = meta.opponent_of(EQUIPO)
        fecha = meta.kickoff_date
        destination = OUTPUT_DIR / f"{EQUIPO}_vs_{rival}_{fecha}.png"
        print(f"  {fecha} vs {rival} ...", end=" ", flush=True)
        try:
            result = lpf.analytics.plot_pass_map_player(
                EQUIPO,
                torneo=TORNEO,
                rival=rival,
                fecha=fecha,
                jugador=JUGADOR,
            )
        except (FileNotFoundError, ValueError) as exc:
            skipped += 1
            print(f"omitido ({exc})")
            continue
        try:
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
        finally:
            plt.close(result["figure"])
        written += 1
        drawn = result["total_passes"]
        missing = result["sin_ubicacion"]
        print(f"{destination.name} ({drawn} pases, {missing} sin ubicación)")

    print(f"listo: {written} mapas, {skipped} partidos sin el jugador")


if __name__ == "__main__":
    main()
