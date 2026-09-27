# Tipos de retorno (TypedDict)

Todas las clases están en `lpf.analytics.types` y se re-exportan desde `lpf.analytics`:

```python
from lpf.analytics import ShotStatsDict, PassStatsDict, NetworkStatsDict
from lpf.analytics import HeatmapStatsDict, XGModelMetricsDict, RadarStatsDict
from lpf.analytics import PlayerRadarStatsDict, PlayerRadarResultDict
from lpf.analytics import ShotMapResultDict, PassMapResultDict, PassNetworkResultDict
from lpf.analytics import PassHeatmapResultDict
```

Sirven para type hints en tu código y documentación de IDE. En runtime son `dict` normales.

---

## `ShotStatsDict`

Retorno de [`analyze_shots`](analyze_shots.md).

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

Retorno de [`analyze_passes`](analyze_passes.md).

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

Retorno de [`analyze_pass_network`](analyze_pass_network.md).

```python
class NetworkStatsDict(TypedDict):
    nodes: list[str]
    top_connections: list[tuple[str, str, int]]  # (from, to, count)
    betweenness_centrality: dict[str, float]
    centralisation_index: float  # Freeman over pases dados; (n−1) in the denominator
    matches_aggregated: int
```

---

## `HeatmapStatsDict`

Retorno de [`analyze_pass_heatmap`](analyze_pass_heatmap.md).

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

## Plus-minus

Método: [`plus_minus.md`](plus_minus.md).

```python
class PlusMinusFitMetricsDict(TypedDict):
    n_matches: int
    n_segments: int
    n_players: int
    n_excluded_incomplete: int
    lambda_: float
    lambda_search: str  # el ajuste escribe "paper_default" (lambda = 16)
    lambda_domain: tuple[float, float]
    val_quadratic_loss: float | None
    paper_lambda_loss: float | None
    home_advantage: float
    coverage: CoverageSummary

class PlusMinusPlayerDict(TypedDict):
    jugador_id: str
    jugador_name: str
    rating: float
    minutes: float
    publicable: bool
    scope: str
    lambda_: float
    coverage: CoverageSummary

class PlusMinusRankingRowDict(TypedDict):
    jugador_id: str
    jugador_name: str
    rating: float
    minutes: float

class PlusMinusRankingDict(TypedDict):
    scope: str
    n_publicable: int
    rows: list[PlusMinusRankingRowDict]
    coverage: CoverageSummary
```

`PlusMinusModel` is the frozen fit artefact (coefficients JSON, not a sklearn estimator).

---

## `RadarStatsDict`

Retorno de [`analyze_radar`](analyze_radar.md).

```python
class RadarStatsDict(TypedDict):
    metrics: dict[str, dict[str, float]]  # equipo → métrica → valor per-90
    metric_names: list[str]               # 8 nombres
    torneo: str
```

---

## `PlayerRadarStatsDict`

Retorno de [`analyze_radar_player`](analyze_radar_player.md).

```python
class PlayerRadarStatsDict(TypedDict):
    scope: str
    torneo: str
    equipo: str
    jugador_id: str
    jugador_name: str
    position_group: str
    position_label: str
    minutes: float
    nineties: float
    appearances: int
    cohort_size: int
    muestra_chica: bool
    coverage: CoverageSummary
    cobertura_incompleta: bool
    axes: list[RadarAxisDict]
```

---

## `ShotMapScoresDict`

Marcador oficial del `*.events.json` (no del catálogo). Anidado en `ShotMapResultDict["scores"]`.
Definido en `lpf.analytics.types` (no está en `__all__` de `lpf.analytics`).

```python
class ShotMapScoresDict(TypedDict):
    score_home: int | None
    score_away: int | None
```

Si falta cualquiera de los dos, el encabezado del mapa muestra `s/d`.

---

## `ShotMapResultDict`

Retorno de [`plot_shot_map_vs_rival` / `plot_shot_map_player`](analyze_shot_map.md).
`figure` es un objeto matplotlib: no entra al envelope JSON de la CLI (`figure_built` sí).

```python
class ShotMapResultDict(TypedDict):
    figure: Figure
    scope: str  # "match-vs-rival" | "player-tournament"
    legend: dict[str, tuple[int, int] | int]
    sin_ubicacion: int
    coverage: CoverageSummary
    scores: ShotMapScoresDict
    total_shots: NotRequired[int]                 # jugador
    total_shots_home: NotRequired[int]            # vs rival
    total_shots_away: NotRequired[int]            # vs rival
    cobertura_incompleta: NotRequired[bool]
    jugador_id: NotRequired[str]
    jugador_name: NotRequired[str]
```

Vs rival: `legend[categoría]` es `(local, visitante)`. Jugador: un `int` por categoría.
Claves de leyenda: `goles`, `al_arco`, `palos`, `bloqueados`, `desviados`.
`sin_ubicacion` queda fuera de esos totales.

---

## `PassMapResultDict`

Retorno de [`plot_pass_map_player`](analyze_pass_map.md).
`figure` es un objeto matplotlib: no entra al envelope JSON de la CLI (`figure_built` sí).

```python
class PassMapResultDict(TypedDict):
    figure: Figure
    scope: str  # "player-match"
    legend: dict[str, int]  # completados, fallidos (solo dibujados)
    total_passes: int
    sin_ubicacion: int
    coverage: CoverageSummary
    cobertura_incompleta: bool
    jugador_id: str
    jugador_name: str
```

`total_passes` es la suma de la leyenda (juego abierto con origen y destino).
`sin_ubicacion` y el balón parado quedan fuera de esos totales.

---

## `PassNetworkResultDict`

Retorno de [`plot_pass_network`](analyze_pass_network_viz.md).
`figure` es un objeto matplotlib: no entra al envelope JSON de la CLI (`figure_built` sí).

```python
class PassNetworkResultDict(TypedDict):
    figure: Figure
    scope: str  # "club-match"
    umbral: int
    total_passes: int
    n_edges: int
    n_nodes: int
    centralisation_index: float  # same formula, on drawn given-passes
    sin_ubicacion: int
    coverage: CoverageSummary
    cobertura_incompleta: bool
```

`total_passes` es la suma de pesos de aristas dibujadas (`weight >= umbral`).
El peso de una arista es pases A→B más B→A entre el mismo par.
`n_nodes` son los jugadores con al menos una de esas aristas.
`sin_ubicacion` son pases titular→titular completados de juego abierto sin coordenadas
usables; no incluye balón parado, suplentes ni fallidos.

---

## `PassHeatmapResultDict`

Retorno de [`plot_pass_heatmap`](analyze_pass_heatmap_viz.md) y
[`plot_danger_pass_heatmap`](analyze_danger_pass_heatmap.md).

```python
class PassHeatmapResultDict(TypedDict):
    figure: Figure
    scope: str  # "club-match" | "club-tournament"
    kind: str  # "passes" | "danger_passes"
    bins_x: int
    bins_y: int
    total_passes: int
    matches_aggregated: int
    sin_ubicacion: int
    coverage: CoverageSummary
    cobertura_incompleta: bool
```

`total_passes` es la suma de orígenes en celdas (no incluye `sin_ubicacion`).

---

## Patrón de uso

```python
stats = lpf.analytics.analyze_shots(equipo="boca-juniors")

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
| `ValueError` | Análisis | Alcance incorrecto (p. ej. pases stats sin `partido`; shot-map con `--jugador` y `--rival`; pass-map sin `--jugador`; `umbral` < 1 en la red de pases) |
| `TypeError` | `fit_xg_model` | Argumentos no permitidos |
| `RuntimeError` | `fit_xg_model` | < 100 tiros en dataset |

Warnings (no excepciones) se emiten vía `logging` para `type_id` desconocidos o jugadores no resueltos en el registry.
