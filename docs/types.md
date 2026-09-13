# Tipos de retorno (TypedDict)

Todas las clases están en `lpf.analytics.types` y se re-exportan desde `lpf.analytics`:

```python
from lpf.analytics import ShotStatsDict, PassStatsDict, NetworkStatsDict
from lpf.analytics import HeatmapStatsDict, XGModelMetricsDict, RadarStatsDict
```

Sirven para type hints en tu código y documentación de IDE. En runtime son `dict` normales.

---

## `ShotStatsDict`

Retorno de [`plot_shots`](plot_shots.md).

```python
class ShotStatsDict(TypedDict):
    total_shots: int
    on_target: int
    goals: int
    xg_sum: float
    xg_per_shot: float
    shots_by_body_part: dict[str, int]
    scope: str
    jugador_id: str | None
    jugador_name: str | None
```

---

## `PassStatsDict`

Retorno de [`plot_passes`](plot_passes.md).

```python
class PassStatsDict(TypedDict):
    total_passes: int
    completed: int
    completion_rate: float       # 0.0 – 1.0
    avg_length_yards: float
    progressive_passes: int
    jugador_id: str | None
    jugador_name: str | None
```

---

## `NetworkStatsDict`

Retorno de [`plot_pass_network`](plot_pass_network.md).

```python
class NetworkStatsDict(TypedDict):
    nodes: list[str]
    top_connections: list[tuple[str, str, int]]  # (from, to, count)
    betweenness_centrality: dict[str, float]
    matches_aggregated: int
```

---

## `HeatmapStatsDict`

Retorno de [`plot_pass_heatmap`](plot_pass_heatmap.md).

```python
class HeatmapStatsDict(TypedDict):
    total_passes: int
    peak_zone_x: float   # 0 – 120
    peak_zone_y: float   # 0 – 80
    scope: str           # "tournament" | "match"
```

---

## `XGModelMetricsDict`

Retorno de [`fit_xg_model`](fit_xg_model.md).

```python
class XGModelMetricsDict(TypedDict):
    auc_roc: float
    brier_score: float
    feature_importances: dict[str, float]
    n_shots_train: int
    n_shots_test: int
```

---

## `RadarStatsDict`

Retorno de [`plot_radar`](plot_radar.md).

```python
class RadarStatsDict(TypedDict):
    metrics: dict[str, dict[str, float]]  # equipo → métrica → valor per-90
    metric_names: list[str]               # 8 nombres
    torneo: str
```

---

## Patrón de uso

```python
fig, stats = lpf.analytics.plot_shots(equipo="boca-juniors")

# Acceso tipado (IDE autocompleta keys)
shots: int = stats["total_shots"]
xg: float = stats["xg_sum"]

# Serializar a JSON
import json
json.dumps(stats)  # shots_by_body_part es dict anidado — compatible
```

---

## Taxonomía de errores

| Excepción | Funciones | Condición |
|-----------|-----------|-----------|
| `FileNotFoundError` | Todas | Raíz inexistente, vacía o sin datos para los selectores (el mensaje incluye ruta y origen) |
| `ValueError` | Análisis | Alcance incorrecto (p. ej. pases sin `partido`) |
| `TypeError` | `fit_xg_model` | Argumentos no permitidos |
| `RuntimeError` | `fit_xg_model` | < 100 tiros en dataset |

Warnings (no excepciones) se emiten vía `logging` para `type_id` desconocidos o jugadores no resueltos en el registry.
