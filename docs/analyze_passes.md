# `analyze_passes`

Estadísticas de pases de un **único partido**.

```python
stats = lpf.analytics.analyze_passes(
    equipo: str,
    partido: str,
    *,
    torneo: str | None = None,
    jugador: str | None = None,
)
```

`partido` es obligatorio. Sin él:

```
ValueError: partido is required for analyze_passes — pass statistics are restricted to a single match
```

[`PassStatsDict`](types.md): `total_passes`, `completed`, `completion_rate`, `avg_length_yards`, `progressive_passes` (≥10 yardas hacia el arco), `jugador_id`, `jugador_name`, `coverage`.
