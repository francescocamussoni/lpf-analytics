"""Heatmaps de pases y de pases de peligro, Rosario Central, Apertura y Clausura 2026.

Un PNG por cruce, punto (salida o recepción) y tipo (pase o peligro).
La API no escribe disco; este script llama ``savefig``.

  python examples/pass_heatmap/example.py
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
_HERE = Path(__file__).resolve().parent
OUTPUT = _HERE / "output"


def _save(result: dict, destination: Path) -> None:
    try:
        result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
    finally:
        plt.close(result["figure"])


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
        print(f"{len(ordered)} partidos -> {output_dir}")
        for meta in ordered:
            rival = meta.opponent_of(EQUIPO)
            stem = f"{EQUIPO}_vs_{rival}_{meta.jornada}.png"
            print(f"  {meta.jornada} vs {rival} ...", end=" ", flush=True)
            totals: list[str] = []
            failed = False
            for punto in ("salida", "recepcion"):
                try:
                    passes = lpf.analytics.plot_pass_heatmap(
                        EQUIPO,
                        anio=ANIO,
                        torneo=torneo,
                        rival=rival,
                        fecha=meta.jornada,
                        jugadores=False,
                        punto=punto,
                    )
                    danger = lpf.analytics.plot_danger_pass_heatmap(
                        EQUIPO,
                        anio=ANIO,
                        torneo=torneo,
                        rival=rival,
                        fecha=meta.jornada,
                        jugadores=False,
                        punto=punto,
                    )
                except (FileNotFoundError, ValueError) as exc:
                    skipped += 1
                    failed = True
                    print(f"omitido ({exc})")
                    break
                _save(passes, output_dir / f"pass_{punto}_{stem}")
                _save(danger, output_dir / f"danger_{punto}_{stem}")
                totals.append(
                    f"{punto} {passes['total_passes']} pases, "
                    f"{danger['total_passes']} de peligro"
                )
            if failed:
                continue
            written += 1
            print(f"{stem} ({'; '.join(totals)})")
    if not found:
        raise SystemExit(
            f"Sin partidos para {EQUIPO} en {ANIO}. Revisá LPF_DATA_ROOT o ./data."
        )
    print(f"listo: {written} cruces, {skipped} partidos omitidos")


if __name__ == "__main__":
    main()
