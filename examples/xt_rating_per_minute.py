"""Rating de amenaza esperada por torneo.

Ajusta la superficie una vez, sobre todos los partidos complete, y calcula
el rating de cada torneo con esa superficie. No vuelve a ajustar.

  python examples/xt_rating_per_minute.py

Entran quienes tienen más de 400 minutos y posesión mayor que cero.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from lpf import analytics
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.models.xt import format_published

_HERE = Path(__file__).resolve().parent
OUTPUT_DIR = _HERE / "output" / "xt"
SURFACE_PATH = OUTPUT_DIR / "superficie.json"
RATING_PATH = OUTPUT_DIR / "rating_por_minuto.csv"


def main() -> None:
    print("Ajustando la superficie sobre todos los partidos complete...")
    surface, metrics = analytics.fit_xt_surface()
    print(
        f"  partidos={metrics['n_matches']} excluidos={metrics['n_excluded']} "
        f"pases={metrics['n_passes']} traslados={metrics['n_carries']} "
        f"tiros={metrics['n_shots']} goles={metrics['n_goals']}"
    )
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SURFACE_PATH.write_text(json.dumps(surface.to_dict()), encoding="utf-8")

    loader = DataLoader.get_instance()
    rows: list[dict[str, object]] = []
    for torneo in loader.list_torneos():
        table = analytics.analyze_xt_rating(surface, torneo=torneo)
        for row in table["rows"]:
            rows.append({"torneo": torneo, **row})
    rows.sort(
        key=lambda row: (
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
                    row["torneo"],
                    row["jugador_id"],
                    row["jugador_name"],
                    f"{float(row['minutes']):.1f}",
                    f"{float(row['possession']):.4f}",
                    row["xt_added_published"],
                    row["rating_published"],
                ]
            )
    print(f"Superficie: {SURFACE_PATH}")
    print(f"Rating: {RATING_PATH} ({len(rows)} filas)")
    print(f"\n{'torneo':<28} {'jugador':<24} {'min':>7} {'rating':>8}")
    for row in rows[:40]:
        print(
            f"{str(row['torneo'])[:28]:<28} "
            f"{str(row['jugador_name'])[:24]:<24} "
            f"{float(row['minutes']):7.0f} "
            f"{format_published(float(row['rating'])):>8}"
        )


if __name__ == "__main__":
    main()
