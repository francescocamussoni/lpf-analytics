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

[`NetworkStatsDict`](types.md): `nodes`, `top_connections`, `betweenness_centrality`,
`centralisation_index`, `matches_aggregated`, `coverage`.
`centralisation_index` es `sum(max − p_i) / ((n − 1) * sum(p_i))` sobre pases **dados**
(grado de salida del grafo). `n` es la cantidad de nodos. No incluye `figure`, `umbral` ni `n_edges`.
