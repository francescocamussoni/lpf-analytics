"""Barras de amenaza de acción, 2026.

El partido Rosario Central vs Argentinos (Clausura) y la liga de cada fase.
La API no escribe disco; este script llama ``savefig``.

  python examples/action_xt_bars/example.py

Necesita ``action_xt_model.json`` en la raíz del repo.
En la liga entran quienes tienen más de 400 minutos.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics import plot_action_xt_bars
from lpf.analytics.models.action_xt import ActionThreatModel

ANIO = 2026
TORNEOS = ("apertura", "clausura")
EQUIPO = "rosario-central"
RIVAL = "argentinos-juniors"
PARTIDO = "clausura"

_HERE = Path(__file__).resolve().parent
ROOT = _HERE.parents[1]
MODEL_PATH = ROOT / "action_xt_model.json"
OUTPUT = _HERE / "output"


def _save(result: dict, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
    finally:
        plt.close(result["figure"])
    print(f"  {destination.name}")


def main() -> None:
    if not MODEL_PATH.is_file():
        raise SystemExit(f"No está el modelo en {MODEL_PATH}. Corré action-xt-fit antes.")
    model = ActionThreatModel.from_bundle(MODEL_PATH)

    match = plot_action_xt_bars(
        model,
        anio=ANIO,
        torneo=PARTIDO,
        equipo=EQUIPO,
        rival=RIVAL,
    )
    _save(match, OUTPUT / f"{EQUIPO}_vs_{RIVAL}_{PARTIDO}.png")

    for torneo in TORNEOS:
        league = plot_action_xt_bars(model, anio=ANIO, torneo=torneo)
        _save(league, OUTPUT / f"liga_{torneo}.png")

    print(f"listo: {OUTPUT}")


if __name__ == "__main__":
    main()
