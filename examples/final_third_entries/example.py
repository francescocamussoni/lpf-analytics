"""Entradas al último tercio de Rosario Central, Clausura 2026.

El torneo completo, más Central vs Newell's y Central vs Gimnasia.
A favor y en contra. La API no escribe disco; este script llama ``savefig``.

  python examples/final_third_entries/example.py

Necesita el xG empaquetado en la carpeta de datos (``xg.joblib``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf.analytics

ANIO = 2026
TORNEO = "clausura"
EQUIPO = "rosario-central"
PARTIDOS = (
    ("newell-s-old-boys", "fecha-08"),
    ("gimnasia-la-plata", "fecha-07"),
)
_HERE = Path(__file__).resolve().parent
OUTPUT = _HERE / "output" / TORNEO


def _save(
    lado: Literal["favor", "contra"],
    destination: Path,
    *,
    rival: str | None = None,
    fecha: str | None = None,
) -> None:
    table = lpf.analytics.analyze_final_third_entries(
        anio=ANIO,
        torneo=TORNEO,
        equipo=EQUIPO,
        lado=lado,
        rival=rival,
        fecha=fecha,
    )
    plotted = lpf.analytics.plot_final_third_entries(table)
    try:
        plotted["figure"].savefig(destination, dpi=150, bbox_inches="tight")
    finally:
        plt.close(plotted["figure"])
    print(
        f"  {destination.name} ({table['n_entries']} entradas, {table['xg_published']} xG)"
    )


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    lados: tuple[Literal["favor", "contra"], ...] = ("favor", "contra")
    for lado in lados:
        _save(lado, OUTPUT / f"{EQUIPO}_{TORNEO}_{lado}.png")
        for rival, fecha in PARTIDOS:
            _save(
                lado,
                OUTPUT / f"{EQUIPO}_vs_{rival}_{fecha}_{lado}.png",
                rival=rival,
                fecha=fecha,
            )


if __name__ == "__main__":
    main()
