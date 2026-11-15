# `analyze_shots`

Estadísticas de tiros y xG para un equipo, torneo, partido o jugador.
**No dibuja** cancha ni PNG. Para mapas usar
[`plot_shot_map_vs_rival` / `plot_shot_map_player`](analyze_shot_map.md)
o `lpf analyze shot-map`.

```python
stats = lpf.analytics.analyze_shots(
    equipo: str,
    *,
    anio: int | None = None,
    torneo: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    xg_model: BaseEstimator | None = None,
)
```

## Parámetros

| Parámetro | Requerido | Descripción |
|-----------|-----------|-------------|
| `equipo` | Sí | Slug del equipo (ej. `"boca-juniors"`) |
| `anio` | Con `torneo` | Año del calendario (`2026`) |
| `torneo` | No | Fase `apertura` o `clausura` |
| `partido` | No | `source_match_id`; filtra a un partido |
| `jugador` | No | Opta `player_id` o `matchName`/apellido |
| `xg_model` | No | Pipeline de `fit_xg_model()`; si es `None`, usa la heurística de distancia y ángulo |

## Qué cuenta como remate

Solo intentos de Opta (`miss`, `post`, `saved`, `blocked`, `goal`). Los **goles en contra** se excluyen.

## Scope

| `torneo` | `partido` | `stats["scope"]` |
|----------|-----------|------------------|
| `None` | `None` | `"team"` |
| set | `None` | `"tournament"` |
| cualquiera | set | `"match"` |
| + `jugador` | | `"player-team"`, `"player-tournament"` o `"player-match"` |

## Retorno

[`ShotStatsDict`](types.md): `total_shots`, `on_target`, `goals`, `xg_sum`, `xg_per_shot`, `shots_by_body_part`, `scope`, `jugador_id`, `jugador_name`, `coverage`.

```python
import lpf.analytics

stats = lpf.analytics.analyze_shots(
    equipo="boca-juniors",
    anio=2026,
    torneo="apertura",
)
print(stats["total_shots"], stats["xg_sum"])
```
