# `analyze_pass_heatmap`

Pico de densidad (KDE) de orígenes de pase.

```python
stats = lpf.analytics.analyze_pass_heatmap(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
)
```

Hace falta `torneo` y/o `partido`. No hay scope “todos los torneos”.

[`HeatmapStatsDict`](types.md): `total_passes`, `peak_zone_x`, `peak_zone_y`, `scope`, `coverage`.
