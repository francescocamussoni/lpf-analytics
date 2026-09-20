# `analyze_radar_player`

Métricas de radar de un jugador de campo en un torneo, **solo el club pedido**.

```python
stats = lpf.analytics.analyze_radar_player(
    equipo: str,
    *,
    torneo: str,
    jugador: str,
)
```

Umbral: 400 minutos en ese club. Arquero o muestra insuficiente → `ValueError`.
Percentiles vs el mismo grupo posicional del torneo. Ejes en castellano (sin “Presiones”).

[`PlayerRadarStatsDict`](types.md). Extra `analytics`.
