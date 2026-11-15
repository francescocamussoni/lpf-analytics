"""Mapas de tiros de Rosario Central, Apertura y Clausura 2026.

Un PNG por cruce y uno por jugador (Ibarra, Di María, Campaz) y fase.
La API no escribe disco; este script llama ``savefig``.

  python examples/shot_map/example.py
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

# (etiqueta en consola, selector para plot_shot_map_player, stem del PNG)
JUGADORES: tuple[tuple[str, str, str], ...] = (
    ("Franco Ibarra", "Ibarra", "ibarra"),
    ("Ángel Di María", "Di María", "di-maria"),
    ("Jamilton Campaz", "Campaz", "campaz"),
)


def _plot_player(torneo: str, selector: str) -> dict:
    """Try the given selector, then fall back to the last name token."""
    queries = [selector]
    last = selector.split()[-1]
    if last not in queries:
        queries.append(last)
    last_error: Exception | None = None
    for query in queries:
        try:
            return lpf.analytics.plot_shot_map_player(
                EQUIPO,
                anio=ANIO,
                torneo=torneo,
                jugador=query,
            )
        except ValueError as exc:
            last_error = exc
    assert last_error is not None
    raise last_error


def _vs_rivales() -> int:
    loader = DataLoader.get_instance()
    written = 0
    for torneo in TORNEOS:
        matches = loader.find_matches(anio=str(ANIO), torneo=torneo, team=EQUIPO)
        if not matches:
            print(f"Sin partidos para {EQUIPO} en {ANIO} {torneo}.")
            continue
        output_dir = OUTPUT / "vs-rivales" / torneo
        output_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(matches, key=lambda meta: (meta.kickoff_date, meta.jornada, meta.rival))
        print(f"{len(ordered)} partidos → {output_dir}")
        for meta in ordered:
            rival = meta.opponent_of(EQUIPO)
            destination = output_dir / f"{EQUIPO}_vs_{rival}_{meta.jornada}.png"
            print(f"  {meta.jornada} vs {rival} …", end=" ", flush=True)
            result = lpf.analytics.plot_shot_map_vs_rival(
                EQUIPO,
                anio=ANIO,
                torneo=torneo,
                rival=rival,
                fecha=meta.jornada,
            )
            try:
                result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            finally:
                plt.close(result["figure"])
            print(destination.name)
            written += 1
    return written


def _jugadores() -> None:
    for torneo in TORNEOS:
        output_dir = OUTPUT / "jugadores" / torneo
        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"{len(JUGADORES)} jugadores → {output_dir}")
        for label, selector, stem in JUGADORES:
            destination = output_dir / f"{stem}.png"
            print(f"  {ANIO} {torneo} {label} …", end=" ", flush=True)
            try:
                result = _plot_player(torneo, selector)
            except ValueError as exc:
                print(f"omitido ({exc})")
                continue
            try:
                result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
                shots = result.get("total_shots", "?")
                print(f"{destination.name} ({shots} tiros)")
            finally:
                plt.close(result["figure"])


def main() -> None:
    written = _vs_rivales()
    if written == 0:
        raise SystemExit(
            f"Sin partidos para {EQUIPO} en {ANIO}. Revisá LPF_DATA_ROOT o ./data."
        )
    _jugadores()


if __name__ == "__main__":
    main()
