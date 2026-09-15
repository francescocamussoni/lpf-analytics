"""Mapa de tiros de Ibarra, Di María y Campaz (Rosario Central, torneo 2026).

Un PNG por jugador, todos los partidos del club en ese torneo.

  python examples/shot_map/rosario_central_jugadores.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf.analytics

TORNEO = "liga-profesional-argentina-2026"
EQUIPO = "rosario-central"
_HERE = Path(__file__).resolve().parent
OUTPUT_DIR = _HERE.parent / "output" / TORNEO / "shot_maps" / "jugadores"

# (etiqueta en consola, selector para plot_shot_map_player, stem del PNG)
JUGADORES: tuple[tuple[str, str, str], ...] = (
    ("Franco Ibarra", "Ibarra", "ibarra"),
    ("Ángel Di María", "Di María", "di-maria"),
    ("Jamilton Campaz", "Campaz", "campaz"),
)


def _plot_player(selector: str) -> dict:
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
                torneo=TORNEO,
                jugador=query,
            )
        except ValueError as exc:
            last_error = exc
    assert last_error is not None
    raise last_error


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{len(JUGADORES)} jugadores → {OUTPUT_DIR}")

    for label, selector, stem in JUGADORES:
        destination = OUTPUT_DIR / f"{stem}.png"
        print(f"  {label} …", end=" ", flush=True)
        result = _plot_player(selector)
        try:
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            shots = result.get("total_shots", "?")
            print(f"{destination.name} ({shots} tiros)")
        finally:
            plt.close(result["figure"])


if __name__ == "__main__":
    main()
