# `analyze_pass_network`

Red de pases (centrality y conexiones) para uno o más partidos.

```python
stats = lpf.analytics.analyze_pass_network(
    equipo: str,
    partidos: list[str],
    *,
    torneo: str | None = None,
)
```

`partidos` no puede ser vacío. Varios IDs agregan pases entre los mismos pares.

[`NetworkStatsDict`](types.md): `nodes`, `top_connections`, `betweenness_centrality`, `matches_aggregated`, `coverage`.
