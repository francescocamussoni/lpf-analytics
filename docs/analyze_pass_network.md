# `analyze_pass_network`

Red de pases **estadística** (centrality y conexiones) para uno o más partidos,
identificados por id. **No dibuja** cancha ni PNG.

Para la figura de un club en un cruce usar [`plot_pass_network`](analyze_pass_network_viz.md)
o `lpf analyze pass-network`.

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
No incluye `figure`, `umbral` ni `n_edges`.
