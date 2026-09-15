# `analyze_radar`

Métricas per-90 de todos los equipos de un torneo.

```python
stats = lpf.analytics.analyze_radar(
    torneo: str,
    *,
    equipo: str | None = None,
)
```

`equipo` se acepta por alineación con la CLI; las métricas incluyen **todos** los clubes del torneo.

Ocho métricas: `shots`, `shots_on_target`, `goals`, `xg_sum` (fallback), `passes_completed`, `pass_accuracy_pct`, `tackles`, `dribbles_completed`.

[`RadarStatsDict`](types.md): `metrics`, `metric_names`, `torneo`, `coverage`.
