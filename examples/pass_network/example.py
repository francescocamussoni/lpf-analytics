"""Red de pases de Rosario Central, Apertura y Clausura 2026.

Un PNG por cruce. La API no escribe disco; este script llama ``savefig``.

  python examples/pass_network/example.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf.analytics
from lpf.analytics.data.loader import DataLoader

ANIO = 2026
TORNEOS = ("apertura", "clausura")
EQUIPO = "rosario-central"
UMBRAL = 2
_HERE = Path(__file__).resolve().parent
OUTPUT = _HERE / "output"


def main() -> None:
    loader = DataLoader.get_instance()
    written = 0
    skipped = 0
    found = False
    for torneo in TORNEOS:
        matches = loader.find_matches(anio=str(ANIO), torneo=torneo, team=EQUIPO)
        if not matches:
            print(f"Sin partidos para {EQUIPO} en {ANIO} {torneo}.")
            continue
        found = True
        output_dir = OUTPUT / torneo
        output_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(matches, key=lambda meta: (meta.kickoff_date, meta.jornada, meta.rival))
        print(f"{len(ordered)} partidos → {output_dir}")
        for meta in ordered:
            rival = meta.opponent_of(EQUIPO)
            destination = output_dir / f"{EQUIPO}_vs_{rival}_{meta.jornada}.png"
            print(f"  {meta.jornada} vs {rival} …", end=" ", flush=True)
            try:
                result = lpf.analytics.plot_pass_network(
                    EQUIPO,
                    anio=ANIO,
                    torneo=torneo,
                    rival=rival,
                    fecha=meta.jornada,
                    umbral=UMBRAL,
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
            print(
                f"{destination.name} "
                f"({result['total_passes']} pases, "
                f"{result['n_edges']} conexiones, "
                f"{result['n_nodes']} jugadores, "
                f"{result['sin_ubicacion']} sin ubicación)"
            )
    if not found:
        raise SystemExit(
            f"Sin partidos para {EQUIPO} en {ANIO}. Revisá LPF_DATA_ROOT o ./data."
        )
    print(f"listo: {written} redes, {skipped} partidos omitidos")


if __name__ == "__main__":
    main()
