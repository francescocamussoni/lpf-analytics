"""xT por posición: rating por 90 y barras, Apertura y Clausura 2026.

Carga ``superficie.json`` de la raíz del repo. Si no está, ajusta la superficie
una vez y la guarda junto a este script. No vuelve a ajustar si el archivo existe.

  python examples/xt_position/example.py

Entran quienes tienen más de 400 minutos y posesión mayor que cero.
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
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.models.xt import ThreatSurface, format_published

ANIO = 2026
TORNEOS = ("apertura", "clausura")
CLUB = "rosario-central"
TOP_LIGA = 15
TOP_CLUB = 11

_HERE = Path(__file__).resolve().parent
ROOT = _HERE.parents[1]
ROOT_SURFACE = ROOT / "superficie.json"
LOCAL_SURFACE = _HERE / "superficie.json"
OUTPUT = _HERE / "output"
RATING_PATH = _HERE / "rating_por_minuto.csv"


def _load_surface() -> ThreatSurface:
    if ROOT_SURFACE.is_file():
        print(f"Cargando {ROOT_SURFACE}")
        return ThreatSurface.from_dict(json.loads(ROOT_SURFACE.read_text(encoding="utf-8")))
    print("Ajustando la superficie sobre todos los partidos complete...")
    surface, metrics = analytics.fit_xt_surface()
    print(
        f"  partidos={metrics['n_matches']} excluidos={metrics['n_excluded']} "
        f"pases={metrics['n_passes']} traslados={metrics['n_carries']} "
        f"tiros={metrics['n_shots']} goles={metrics['n_goals']}"
    )
    LOCAL_SURFACE.write_text(json.dumps(surface.to_dict()), encoding="utf-8")
    print(f"Superficie: {LOCAL_SURFACE}")
    return surface


def _write_full_rating(surface: ThreatSurface) -> None:
    loader = DataLoader.get_instance()
    rows: list[dict[str, object]] = []
    phases = sorted({(meta.anio, meta.torneo) for meta in loader.find_matches()})
    for anio, torneo in phases:
        table = analytics.analyze_xt_rating(surface, anio=int(anio), torneo=torneo)
        for row in table["rows"]:
            rows.append({"anio": anio, "torneo": torneo, **row})
    rows.sort(
        key=lambda row: (
            str(row["anio"]),
            str(row["torneo"]),
            -float(row["rating"]),
            -float(row["minutes"]),
            str(row["jugador_id"]),
        )
    )
    with RATING_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "anio",
                "torneo",
                "jugador_id",
                "jugador",
                "minutos",
                "posesion",
                "amenaza",
                "rating",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row["anio"],
                    row["torneo"],
                    row["jugador_id"],
                    row["jugador_name"],
                    f"{float(row['minutes']):.1f}",
                    f"{float(row['possession']):.4f}",
                    row["xt_added_published"],
                    row["rating_published"],
                ]
            )
    print(f"Rating: {RATING_PATH} ({len(rows)} filas)")
    print(f"\n{'fase':<20} {'jugador':<24} {'min':>7} {'rating':>8}")
    for row in rows[:40]:
        print(
            f"{str(row['anio']) + ' ' + str(row['torneo']):<20} "
            f"{str(row['jugador_name'])[:24]:<24} "
            f"{float(row['minutes']):7.0f} "
            f"{format_published(float(row['rating'])):>8}"
        )


def _top(rows: list[dict], limit: int) -> list[dict]:
    ordered = sorted(
        rows,
        key=lambda row: (-float(row["xt_added"]), -float(row["minutes"]), str(row["jugador_id"])),
    )
    return ordered[:limit]


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def _save_sum_bars(
    path: Path,
    rows: list[dict],
    *,
    torneo: str,
    equipo: str | None,
    credit: str,
) -> None:
    """Top bars. Styling lives in the viz module; the first row stays on top."""
    from lpf.analytics.viz.hbar import club_bar_color, draw_ranked_bars, season_header

    path.parent.mkdir(parents=True, exist_ok=True)
    detail = "xT neto" if credit == "net" else "xT sumado"
    figure = draw_ranked_bars(
        rows,
        values=[float(row["xt_added"]) for row in rows],
        names=[str(row["jugador_name"]) for row in rows],
        published=[str(row["xt_added_published"]) for row in rows],
        xlabel=detail,
        footer=f"{len(rows)} jugadores",
        header=season_header(anio=ANIO, torneo=torneo, equipo=equipo, detail=detail),
        bar_color=club_bar_color(equipo),
        label_gid="xt-sum-bar",
    )
    figure.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(figure)


def _save_rating_bars(
    surface: ThreatSurface, torneo: str, credit: str, equipo: str | None, path: Path
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    result = analytics.plot_xt_bars(
        surface, anio=ANIO, torneo=torneo, credit=credit, equipo=equipo
    )
    result["figure"].savefig(path, dpi=150, bbox_inches="tight")
    plt.close(result["figure"])
    print(f"  barras: {path.name} ({result['n_players']} jugadores)")


def _plots(surface: ThreatSurface) -> None:
    for torneo in TORNEOS:
        tables = _HERE / torneo
        figures = OUTPUT / torneo
        for credit in ("added", "net"):
            try:
                league = analytics.analyze_xt_rating(
                    surface, anio=ANIO, torneo=torneo, credit=credit
                )
                club = analytics.analyze_xt_rating(
                    surface, anio=ANIO, torneo=torneo, credit=credit, equipo=CLUB
                )
            except (FileNotFoundError, ValueError) as exc:
                print(f"{ANIO} {torneo} {credit}: omitido ({exc})")
                continue
            league_top = _top(league["rows"], TOP_LIGA)
            club_top = _top(club["rows"], TOP_CLUB)
            label = f"{ANIO} {torneo}"
            _print_table(f"Liga {label}, {credit}, {TOP_LIGA} que más xT suman", league_top)
            _print_table(f"{CLUB} {label}, {credit}, {TOP_CLUB} que más xT suman", club_top)
            _write_csv(tables / f"liga_{credit}.csv", league_top)
            _write_csv(tables / f"{CLUB}_{credit}.csv", club_top)
            _save_sum_bars(
                figures / f"liga_{credit}_top{TOP_LIGA}.png",
                league_top,
                torneo=torneo,
                equipo=None,
                credit=credit,
            )
            _save_sum_bars(
                figures / f"{CLUB}_{credit}_top{TOP_CLUB}.png",
                club_top,
                torneo=torneo,
                equipo=CLUB,
                credit=credit,
            )
            _save_rating_bars(surface, torneo, credit, None, figures / f"barras_liga_{credit}.png")
            _save_rating_bars(
                surface, torneo, credit, CLUB, figures / f"barras_{CLUB}_{credit}.png"
            )
    print(f"\nFiguras en {OUTPUT}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    surface = _load_surface()
    _write_full_rating(surface)
    _plots(surface)


if __name__ == "__main__":
    main()
