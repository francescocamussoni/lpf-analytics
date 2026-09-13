# `plot_radar`

Gráfico tipo pizza/radar (`mplsoccer.PyPizza`) con métricas per-90 de todos los equipos de un torneo.

```python
fig, stats = lpf.analytics.plot_radar(
    torneo: str,
    *,
    equipo: str | None = None,
)
```

---

## Parámetros

| Parámetro | Requerido | Descripción |
|-----------|-----------|-------------|
| `torneo` | Sí | Slug de temporada (ej. `"liga-profesional-argentina-2026"`) |
| `equipo` | No | Equipo a **resaltar**; el resto se muestra en gris |

---

## Reglas de scope

- Siempre a nivel **torneo** (todos los equipos con datos en esa carpeta).
- `equipo=None`: todos los equipos con el mismo peso visual (sin highlight).
- `equipo` set: polígono del equipo destacado; demás equipos como contornos grises.

---

## Las 8 métricas (per 90 minutos)

| Métrica | Descripción |
|---------|-------------|
| `shots` | Tiros |
| `shots_on_target` | Tiros al arco |
| `goals` | Goles |
| `xg_sum` | xG total (fallback distancia+ángulo) |
| `passes_completed` | Pases completados |
| `pass_accuracy_pct` | % de precisión de pase |
| `tackles` | Entradas |
| `dribbles_completed` | Regates completados |

Los valores en el gráfico son **percentiles** dentro del torneo (0–100), no valores absolutos per-90 en los ejes.

---

## Retorno

### Figura

`mplsoccer.PyPizza` con 8 ejes, etiquetas en español/inglés según implementación del analyzer.

### `RadarStatsDict`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `metrics` | `dict[str, dict[str, float]]` | Por equipo, valores per-90 crudos por métrica |
| `metric_names` | `list[str]` | Nombres de las 8 métricas |
| `torneo` | `str` | Slug del torneo analizado |

---

## Ejemplos

### Torneo con highlight

```python
fig, stats = lpf.analytics.plot_radar(
    torneo="liga-profesional-argentina-2026",
    equipo="river-plate",
)

print(f"Equipos: {list(stats['metrics'].keys())}")
print(f"Métricas: {stats['metric_names']}")
print(f"River xG/90: {stats['metrics']['river-plate']['xg_sum']:.2f}")
```

### Comparar valores crudos (sin gráfico)

```python
fig, stats = lpf.analytics.plot_radar(
    torneo="liga-profesional-argentina-2026",
)

for team, m in sorted(stats["metrics"].items(), key=lambda x: -x[1]["goals"]):
    print(f"{team}: {m['goals']:.2f} goles/90")
```

---

## Errores

| Excepción | Causa |
|-----------|-------|
| `FileNotFoundError` | Raíz inexistente o `torneo` ausente bajo `events/` (el mensaje lista torneos disponibles) |

---

## Notas

- Los minutos jugados se estiman por cantidad de partidos del equipo en el torneo.
- xG en radar usa siempre `FallbackXGStrategy` (no el modelo de `fit_xg_model`).
- Referencia Soccermatics: `1_radar_plots/plot_RadarPlot.py`.
