"""Rating de amenaza esperada por minuto, sobre todos los partidos complete.

Ajusta la cadena de Markov una vez (los dos torneos juntos, cada partido
una vez) y suma la contribución de cada jugador. El rating es esa suma
dividida por los minutos en el campo, no por la cantidad de partidos.

El comando ``xt-ranking`` divide por partidos jugados. Este script no lo
cambia: es un corte aparte.

  python examples/xt_rating_per_minute.py

``MIN_MINUTES`` es el piso para entrar en la tabla. Quien jugó menos
queda afuera.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import lpf.analytics
from lpf.analytics.analysis.lineup import player_minutes, segment_match
from lpf.analytics.analysis.xt_chain import strategy_for_chain
from lpf.analytics.analysis.xt_contribution import valued_actions
from lpf.analytics.data.loader import DataLoader, MatchMeta
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.models.xt import format_published
from lpf.core.coverage import Coverage

# Minutos mínimos para aparecer en el rating.
MIN_MINUTES = 540.0
# Cuántas filas imprimir. El CSV lleva la tabla completa.
TOP_N = 40

_HERE = Path(__file__).resolve().parent
OUTPUT_DIR = _HERE / "output" / "xt"
CHAIN_PATH = OUTPUT_DIR / "cadena.json"
RATING_PATH = OUTPUT_DIR / "rating_por_minuto.csv"


def _home_away_ids(loader: DataLoader, meta: MatchMeta) -> tuple[str, str] | None:
    payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
    home_slug = slugify_team_name(str(payload.get("home_team") or ""))
    away_slug = slugify_team_name(str(payload.get("away_team") or ""))
    if not home_slug or not away_slug:
        return None
    try:
        return (
            loader.team_id_for_match(meta, home_slug),
            loader.team_id_for_match(meta, away_slug),
        )
    except ValueError:
        return None


def _display_name(registry: PlayerRegistry, player_id: str, years: set[int]) -> str:
    if not years:
        return player_id
    try:
        return registry.get_name(player_id, year=max(years))
    except FileNotFoundError:
        return player_id


def main() -> None:
    print("Ajustando la cadena sobre todos los partidos complete...")
    chain, metrics = lpf.analytics.fit_xt_chain()
    print(
        f"  partidos={metrics['n_matches']} excluidos={metrics['n_excluded']} "
        f"pases={metrics['n_passes']} tiros={metrics['n_shots']} "
        f"pérdidas={metrics['n_losses']} xg_source={metrics['xg_source']}"
    )

    loader = DataLoader.get_instance()
    registry = PlayerRegistry.get_instance()
    strategy = strategy_for_chain(chain, None)
    totals: dict[str, float] = defaultdict(float)
    minutes: dict[str, float] = defaultdict(float)
    matches: dict[str, int] = defaultdict(int)
    years: dict[str, set[int]] = defaultdict(set)

    metas = [meta for meta in loader.find_matches() if meta.coverage == Coverage.complete]
    print(f"Sumando contribución y minutos en {len(metas)} partidos...")
    used = 0
    for index, meta in enumerate(metas, start=1):
        sides = _home_away_ids(loader, meta)
        if sides is None:
            continue
        home_id, away_id = sides
        events = loader.load_full_match_events(meta)
        segments = segment_match(
            events,
            match_id=meta.match_id,
            kickoff_date=meta.kickoff_date,
            home_team_id=home_id,
            away_team_id=away_id,
        )
        match_minutes = player_minutes(segments)
        if not match_minutes:
            continue
        year = int(meta.kickoff_date[:4])
        for player_id, played in match_minutes.items():
            if played <= 0:
                continue
            minutes[player_id] += played
            matches[player_id] += 1
            years[player_id].add(year)
        for action in valued_actions(
            events, chain, match_id=meta.match_id, strategy=strategy
        ):
            totals[action.player_id] += action.contribution
        used += 1
        if index % 50 == 0 or index == len(metas):
            print(f"  {index}/{len(metas)}")

    rows: list[dict[str, object]] = []
    for player_id, played in minutes.items():
        if played < MIN_MINUTES or played <= 0:
            continue
        total = totals.get(player_id, 0.0)
        rating = total / played
        rows.append(
            {
                "jugador_id": player_id,
                "jugador": _display_name(registry, player_id, years[player_id]),
                "total": total,
                "minutos": played,
                "rating_por_minuto": rating,
                "por_90": rating * 90.0,
                "partidos": matches[player_id],
            }
        )
    rows.sort(
        key=lambda row: (
            -float(row["rating_por_minuto"]),
            -float(row["total"]),
            str(row["jugador_id"]),
        )
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CHAIN_PATH.write_text(json.dumps(chain.to_dict()), encoding="utf-8")
    with RATING_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "rank",
                "jugador_id",
                "jugador",
                "total",
                "minutos",
                "rating_por_minuto",
                "por_90",
                "partidos",
            ]
        )
        for rank, row in enumerate(rows, start=1):
            writer.writerow(
                [
                    rank,
                    row["jugador_id"],
                    row["jugador"],
                    f"{float(row['total']):.6f}",
                    f"{float(row['minutos']):.1f}",
                    f"{float(row['rating_por_minuto']):.8f}",
                    f"{float(row['por_90']):.6f}",
                    row["partidos"],
                ]
            )

    print(
        f"\n{len(rows)} jugadores con al menos {MIN_MINUTES:g} minutos "
        f"({used} partidos con once)."
    )
    print(f"Cadena: {CHAIN_PATH}")
    print(f"Rating: {RATING_PATH}")
    print(f"\nTop {min(TOP_N, len(rows))} por contribución / minuto:\n")
    print(f"{'#':>4}  {'jugador':<28} {'total':>8} {'min':>7} {'por 90':>8} {'PJ':>4}")
    for rank, row in enumerate(rows[:TOP_N], start=1):
        print(
            f"{rank:4d}  {str(row['jugador'])[:28]:<28} "
            f"{format_published(float(row['total'])):>8} "
            f"{float(row['minutos']):7.0f} "
            f"{float(row['por_90']):8.3f} "
            f"{int(row['partidos']):4d}"
        )


if __name__ == "__main__":
    main()
