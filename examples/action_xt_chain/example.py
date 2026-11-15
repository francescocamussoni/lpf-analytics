"""Cadenas de acción de Rosario Central vs Argentinos, Clausura 2026.

Las cinco de mayor amenaza, y hasta dos que terminan en disparo.
La API no escribe disco; este script llama ``savefig``.

  python examples/action_xt_chain/example.py

Necesita ``action_xt_model.json`` en la raíz del repo.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.analysis.action_xt_chains import list_ranked_chains
from lpf.analytics.models.action_xt import ActionThreatModel
from lpf.analytics.viz.action_xt import plot_action_xt_chain

ANIO = 2026
TORNEO = "clausura"
EQUIPO = "rosario-central"
RIVAL = "argentinos-juniors"
TOP = 5
SHOTS = 2

_HERE = Path(__file__).resolve().parent
ROOT = _HERE.parents[1]
MODEL_PATH = ROOT / "action_xt_model.json"
OUTPUT = _HERE / "output"


def _save(chain: object, destination: Path, *, club: str, rival: str) -> None:
    result = plot_action_xt_chain(chain, club_slug=club, rival_slug=rival)
    try:
        result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
    finally:
        plt.close(result["figure"])
    print(f"  {destination.name} ({result['danger_published']})")


def main() -> None:
    if not MODEL_PATH.is_file():
        raise SystemExit(f"No está el modelo en {MODEL_PATH}. Corré action-xt-fit antes.")
    model = ActionThreatModel.from_bundle(MODEL_PATH)
    chains = list_ranked_chains(
        model,
        anio=ANIO,
        torneo=TORNEO,
        equipo=EQUIPO,
        rival=RIVAL,
        n=500,
    )
    if not chains:
        raise SystemExit(f"Sin cadenas de {EQUIPO} vs {RIVAL} en {ANIO} {TORNEO}.")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    print(f"{len(chains)} cadenas; top {TOP} → {OUTPUT}")
    for index, chain in enumerate(chains[:TOP], start=1):
        _save(chain, OUTPUT / f"top-{index:02d}.png", club=EQUIPO, rival=RIVAL)

    shots = [chain for chain in chains if chain.shot_end][:SHOTS]
    print(f"{len(shots)} cadenas con disparo")
    for index, chain in enumerate(shots, start=1):
        _save(chain, OUTPUT / f"shot-{index:02d}.png", club=EQUIPO, rival=RIVAL)


if __name__ == "__main__":
    main()
