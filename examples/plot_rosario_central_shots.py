"""
Mapas de tiros de Rosario Central — Liga Profesional 2025 y 2026.

Genera:
  1. Un PNG por partido: tiros de Central (ataca a la derecha) contra los del
     rival (ataca a la izquierda), diferenciados por color.
  2. Un PNG por jugador y torneo: Di María, Campaz e Ibarra (scope torneo).

Salida en ``examples/output/{torneo}/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import lpf
import lpf.analytics
from lpf.analytics.data.loader import DataLoader, MatchMeta

EQUIPO = "rosario-central"

TORNEOS = (
    "liga-profesional-argentina-2026",
    "liga-profesional-argentina-2025",
)

JUGADORES = (
    ("di-maria", "7glxasv2ed6ey82dknto1y66t", "Ángel Fabián Di María"),
    ("campaz", "b3aj3b1vk1pbggkchhu28pn1l", "Jaminton Leandro Campaz"),
    ("ibarra", "esejxbb5upv0nofhq1qfnex62", "Franco Gabriel Ibarra"),
)


def _matches(loader: DataLoader, torneo: str) -> list[MatchMeta]:
    return sorted(
        loader.find_matches(season_slug=torneo, team=EQUIPO),
        key=lambda m: (m.kickoff_date, m.match_id),
    )


def plot_shots_vs_rivales(
    torneo: str,
    matches: list[MatchMeta],
    output_dir: Path,
) -> None:
    """Guarda un mapa de tiros de Central y su rival por partido."""
    output_dir.mkdir(parents=True, exist_ok=True)

    for meta in matches:
        rival = meta.opponent_of(EQUIPO)
        fig, stats = lpf.analytics.plot_shots(
            equipo=EQUIPO,
            torneo=torneo,
            partido=meta.match_id,
            incluir_rival=True,
        )
        path = output_dir / f"rosario-central_vs_{rival}_{meta.kickoff_date}.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(
            f"  [{torneo}] vs {rival} ({meta.kickoff_date}): "
            f"{stats['total_shots']} tiros, {stats['goals']} goles -> {path.name}"
        )


def plot_shots_jugadores(torneo: str, output_dir: Path) -> None:
    """Guarda mapas de tiros por jugador en el torneo completo."""
    output_dir.mkdir(parents=True, exist_ok=True)

    for slug, player_id, label in JUGADORES:
        fig, stats = lpf.analytics.plot_shots(
            equipo=EQUIPO,
            torneo=torneo,
            jugador=player_id,
        )
        path = output_dir / f"{slug}.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        name = stats["jugador_name"] or label
        print(
            f"  [{torneo}] {name}: {stats['total_shots']} tiros, "
            f"{stats['goals']} goles -> {path.name}"
        )


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    data_root = script_dir.parent / "data"

    if not data_root.is_dir():
        print(f"ERROR: no existe el directorio de datos: {data_root}", file=sys.stderr)
        return 1

    lpf.configure(data_root=data_root)
    loader = DataLoader.get_instance()
    base_out = script_dir / "output"

    print(f"Data root: {data_root}")
    print(f"Output:    {base_out}\n")

    for torneo in TORNEOS:
        matches = _matches(loader, torneo)
        print(f"=== {torneo} — {len(matches)} partidos ===")

        plot_shots_vs_rivales(
            torneo,
            matches,
            base_out / torneo / "vs-rivales",
        )
        print()
        plot_shots_jugadores(torneo, base_out / torneo / "jugadores")
        print()

    print("Listo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
