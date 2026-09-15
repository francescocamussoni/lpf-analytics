"""Mapa de tiros: Rosario Central vs cada rival del torneo 2026.

Un PNG por cruce. La API no escribe disco; este script llama ``savefig``.

  python examples/shot_map/rosario_central_vs_rivales.py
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
OUTPUT_DIR = _HERE.parent / "output" / TORNEO / "shot_maps" / "vs-rivales"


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
    print(f"{len(ordered)} partidos → {OUTPUT_DIR}")

    for meta in ordered:
        rival = meta.opponent_of(EQUIPO)
        fecha = meta.kickoff_date
        destination = OUTPUT_DIR / f"{EQUIPO}_vs_{rival}_{fecha}.png"
        print(f"  {fecha} vs {rival} …", end=" ", flush=True)
        result = lpf.analytics.plot_shot_map_vs_rival(
            EQUIPO,
            torneo=TORNEO,
            rival=rival,
            fecha=fecha,
        )
        try:
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
        finally:
            plt.close(result["figure"])
        print(destination.name)


if __name__ == "__main__":
    main()
