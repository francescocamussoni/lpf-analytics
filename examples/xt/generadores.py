"""Quiénes más xT suman, en added y en net, y las barras del rating.

Usa la superficie ya ajustada en la raíz del repo. No vuelve a ajustar.
El recorte de un club cuenta minutos, posesión y xT solo en ese club.

  python examples/xt/generadores.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf import analytics
from lpf.analytics.models.xt import ThreatSurface

TORNEO = "liga-profesional-argentina-2026"
CLUB = "rosario-central"
TOP_LIGA = 15
TOP_CLUB = 11

ROOT = Path(__file__).resolve().parents[2]
SURFACE_PATH = ROOT / "superficie.json"
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "output" / TORNEO / "xt"


def _top(rows: list[dict], limit: int) -> list[dict]:
    ordered = sorted(
        rows,
        key=lambda row: (-float(row["xt_added"]), -float(row["minutes"]), str(row["jugador_id"])),
    )
    return ordered[:limit]


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["puesto", "jugador_id", "jugador", "minutos", "posesion", "xt_sumado", "rating"]
        )
        for index, row in enumerate(rows, start=1):
            writer.writerow(
                [
                    index,
                    row["jugador_id"],
                    row["jugador_name"],
                    f"{float(row['minutes']):.1f}",
                    f"{float(row['possession']):.4f}",
                    row["xt_added_published"],
                    row["rating_published"],
                ]
            )


def _print_table(title: str, rows: list[dict]) -> None:
    print(f"\n{title}")
    print(f"{'#':>2}  {'jugador':<28} {'min':>7} {'xT':>8} {'rating':>8}")
    for index, row in enumerate(rows, start=1):
        print(
            f"{index:>2}  {str(row['jugador_name'])[:28]:<28} "
            f"{float(row['minutes']):7.0f} "
            f"{row['xt_added_published']:>8} {row['rating_published']:>8}"
        )


def _save_sum_bars(path: Path, title: str, rows: list[dict]) -> None:
    """Barras del recorte, ordenadas por xT sumado. El primero queda arriba."""
    ordered = list(reversed(rows))
    fig, ax = plt.subplots(figsize=(10, max(3.5, 0.45 * max(len(ordered), 1))))
    positions = list(range(len(ordered)))
    ax.barh(positions, [float(row["xt_added"]) for row in ordered], color="#3DDC97")
    ax.set_yticks(positions, [str(row["jugador_name"]) for row in ordered])
    ax.set_xlabel("xT sumado")
    ax.set_title(title)
    for index, row in enumerate(ordered):
        ax.text(float(row["xt_added"]), index, f"  {row['xt_added_published']}", va="center")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _save_rating_bars(surface: ThreatSurface, credit: str, equipo: str | None, path: Path) -> None:
    result = analytics.plot_xt_bars(surface, torneo=TORNEO, credit=credit, equipo=equipo)
    result["figure"].savefig(path, dpi=120)
    plt.close(result["figure"])
    print(f"  barras: {path.name} ({result['n_players']} jugadores)")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not SURFACE_PATH.is_file():
        raise SystemExit(f"No está la superficie en {SURFACE_PATH}. Corré xt-fit antes.")
    surface = ThreatSurface.from_dict(json.loads(SURFACE_PATH.read_text(encoding="utf-8")))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for credit in ("added", "net"):
        league = analytics.analyze_xt_rating(surface, torneo=TORNEO, credit=credit)
        club = analytics.analyze_xt_rating(
            surface, torneo=TORNEO, credit=credit, equipo=CLUB
        )
        league_top = _top(league["rows"], TOP_LIGA)
        club_top = _top(club["rows"], TOP_CLUB)
        _print_table(f"Liga {TORNEO}, {credit}, {TOP_LIGA} que más xT suman", league_top)
        _print_table(f"{CLUB}, {credit}, {TOP_CLUB} que más xT suman", club_top)
        _write_csv(OUTPUT_DIR / f"liga_{credit}.csv", league_top)
        _write_csv(OUTPUT_DIR / f"{CLUB}_{credit}.csv", club_top)
        _save_sum_bars(
            OUTPUT_DIR / f"liga_{credit}_top{TOP_LIGA}.png",
            f"{TORNEO} · {credit} · {TOP_LIGA} que más xT suman",
            league_top,
        )
        _save_sum_bars(
            OUTPUT_DIR / f"{CLUB}_{credit}_top{TOP_CLUB}.png",
            f"{CLUB} · {credit} · {TOP_CLUB} que más xT suman",
            club_top,
        )
        _save_rating_bars(surface, credit, None, OUTPUT_DIR / f"barras_liga_{credit}.png")
        _save_rating_bars(surface, credit, CLUB, OUTPUT_DIR / f"barras_{CLUB}_{credit}.png")

    print(f"\nArchivos en {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
