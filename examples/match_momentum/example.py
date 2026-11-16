"""Momentum de Rosario Central contra Newell's, Clausura 2026, fecha 08.

Un PNG por modelo. La API no escribe disco; este script llama ``savefig``.

  python examples/match_momentum/example.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf.analytics

ANIO = 2026
TORNEO = "clausura"
EQUIPO = "rosario-central"
RIVAL = "newell-s-old-boys"
FECHA = "fecha-08"
_HERE = Path(__file__).resolve().parent
OUTPUT = _HERE / "output" / TORNEO


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for source in ("position", "action"):
        destination = OUTPUT / f"{EQUIPO}_vs_{RIVAL}_{FECHA}_{source}.png"
        print(f"{source} ...", end=" ", flush=True)
        result = lpf.analytics.analyze_match_momentum(
            anio=ANIO,
            torneo=TORNEO,
            equipo=EQUIPO,
            rival=RIVAL,
            fecha=FECHA,
            source=source,
        )
        plotted = lpf.analytics.plot_match_momentum(result)
        try:
            plotted["figure"].savefig(destination, dpi=150, bbox_inches="tight")
        finally:
            plt.close(plotted["figure"])
        score = result["score"]
        print(f"{destination.name} ({score['home']}–{score['away']})")


if __name__ == "__main__":
    main()
