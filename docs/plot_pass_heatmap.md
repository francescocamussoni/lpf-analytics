# `plot_pass_heatmap`

Heatmap de densidad (KDE) de los **puntos de origen** de los pases.

```python
fig, stats = lpf.analytics.plot_pass_heatmap(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
)
```

---

## Parámetros

| Parámetro | Requerido | Descripción |
|-----------|-----------|-------------|
| `equipo` | Sí | Slug del equipo |
| `torneo` | Condicional | Agrega todos los partidos del equipo en ese torneo |
| `partido` | Condicional | Scope a un solo partido |

**Al menos uno** de `torneo` o `partido` debe estar definido.

---

## Reglas de scope

| Configuración | Comportamiento | `stats["scope"]` |
|---------------|----------------|------------------|
| Solo `torneo` | Todos los pases del equipo en el torneo | `"tournament"` |
| Solo `partido` | Pases del equipo en ese partido | `"match"` |
| Ambos | Partido, validando que pertenezca al torneo | `"match"` |
| Ninguno | Error | — |

---

## Retorno

### Figura

- KDE con `scipy.stats.gaussian_kde` sobre coordenadas `(x, y)` de origen de pase.
- Overlay sobre cancha StatsBomb.

**Fallbacks automáticos** (partidos con pocos pases):

- Menos de 3 puntos o matriz de covarianza singular → scatter o marcador en posición media en lugar de KDE suave.

### `HeatmapStatsDict`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `total_passes` | `int` | Pases incluidos en el heatmap |
| `peak_zone_x` | `float` | Coordenada X del pico de densidad (0–120) |
| `peak_zone_y` | `float` | Coordenada Y del pico (0–80) |
| `scope` | `str` | `"tournament"` o `"match"` |

---

## Ejemplos

### Torneo completo

```python
fig, stats = lpf.analytics.plot_pass_heatmap(
    equipo="belgrano",
    torneo="liga-profesional-argentina-2026",
)

print(f"Pico en ({stats['peak_zone_x']:.1f}, {stats['peak_zone_y']:.1f})")
```

### Un partido

```python
fig, stats = lpf.analytics.plot_pass_heatmap(
    equipo="boca-juniors",
    partido="1cozui22l093mgdx7d0il5bf8",
)
```

### Torneo + partido (validación cruzada)

```python
fig, stats = lpf.analytics.plot_pass_heatmap(
    equipo="boca-juniors",
    torneo="liga-profesional-argentina-2026",
    partido="1cozui22l093mgdx7d0il5bf8",
)
```

---

## Errores

| Excepción | Causa |
|-----------|-------|
| `ValueError` | Ni `torneo` ni `partido`; o partido no pertenece al torneo indicado |
| `FileNotFoundError` | Raíz inexistente, sin eventos, o equipo/torneo/partido no encontrado |

---

## Notas

- No existe scope "todos los torneos" para heatmaps (a diferencia de `plot_shots`).
- Referencia Soccermatics: `4_passing_heat_maps/plot_PassHeatMap.ipynb`.
