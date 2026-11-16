"""Mapas de xT de Ibarra y Di María, Rosario Central, Clausura 2026.

El torneo completo y Central contra Newell's de la fecha 8.
La API no escribe disco; este script llama ``savefig``.

  python examples/player_action_xt/example.py

Necesita el modelo de action xT empaquetado (``load_action_xt``).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf.analytics
from lpf.analytics.models.store import load_action_xt

ANIO = 2026
TORNEO = "clausura"
EQUIPO = "rosario-central"
JUGADORES = (
    ("Ibarra", "ibarra"),
    ("Di María", "di-maria"),
)
RIVAL = "newell-s-old-boys"
FECHA = "fecha-08"
_HERE = Path(__file__).resolve().parent
OUTPUT = _HERE / "output" / TORNEO


def _save(
    model,
    destination: Path,
    jugador: str,
    *,
    rival: str | None = None,
    fecha: str | None = None,
) -> None:
    table = lpf.analytics.analyze_player_action_xt(
        model,
        anio=ANIO,
        torneo=TORNEO,
        equipo=EQUIPO,
        jugador=jugador,
        rival=rival,
        fecha=fecha,
    )
    plotted = lpf.analytics.plot_player_action_xt(table)
    try:
        plotted["figure"].savefig(destination, dpi=150, bbox_inches="tight")
    finally:
        plt.close(plotted["figure"])
    print(
        f"  {destination.name} ({table['n_actions']} acciones, {table['threat_published']} xT)"
    )


def main() -> None:
    model = load_action_xt()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for jugador, stem in JUGADORES:
        _save(model, OUTPUT / f"{EQUIPO}_{TORNEO}_{stem}.png", jugador)
        _save(
            model,
            OUTPUT / f"{EQUIPO}_vs_{RIVAL}_{FECHA}_{stem}.png",
            jugador,
            rival=RIVAL,
            fecha=FECHA,
        )


if __name__ == "__main__":
    main()
