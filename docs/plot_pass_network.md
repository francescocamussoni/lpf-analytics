# `plot_pass_network`

Red de pases entre jugadores: nodos en posición media en cancha, aristas por frecuencia de conexión.

```python
fig, stats = lpf.analytics.plot_pass_network(
    equipo: str,
    partidos: list[str],
    *,
    torneo: str | None = None,
)
```

---

## Parámetros

| Parámetro | Requerido | Descripción |
|-----------|-----------|-------------|
| `equipo` | Sí | Slug del equipo |
| `partidos` | Sí | Lista de uno o más `source_match_id` |
| `torneo` | No | Slug de torneo para resolución de archivos |

---

## Reglas de scope

- **Un partido**: red de ese partido.
- **Varios partidos**: red **agregada** — se suman pases entre los mismos pares de jugadores.
- El título indica `· N matches` cuando `len(partidos) > 1`.

`partidos` no puede ser lista vacía.

---

## Retorno

### Figura

- Nodos: jugadores con `matchName` desde `PlayerRegistry` (`players_{año}.json`).
- Posición del nodo: promedio `(x, y)` de todos los eventos del jugador en el/los partido(s).
- Aristas: grosor proporcional a cantidad de pases entre par de jugadores.
- Dirección: del pasador al receptor inferido.

### `NetworkStatsDict`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `nodes` | `list[str]` | Nombres de jugadores en la red |
| `top_connections` | `list[tuple[str, str, int]]` | Top pares `(pasador, receptor, count)` |
| `betweenness_centrality` | `dict[str, float]` | Centralidad de intermediación por jugador |
| `matches_aggregated` | `int` | Cantidad de partidos agregados |

---

## Inferencia del receptor (Opta)

Opta F24 **no** guarda el ID del receptor en el evento de pase. La librería infiere:

> El receptor es el `player_id` del **siguiente evento del mismo equipo** en la secuencia del partido.

Es la aproximación estándar en análisis con Opta. Pases que terminan en saque de banda, falta o pérdida pueden no tener receptor válido y se omiten de la red.

---

## Ejemplos

### Un partido

```python
fig, stats = lpf.analytics.plot_pass_network(
    equipo="boca-juniors",
    partidos=["1cozui22l093mgdx7d0il5bf8"],
    torneo="liga-profesional-argentina-2026",
)
```

### Varios partidos (muestra mayor)

```python
PARTIDOS = [
    "1cozui22l093mgdx7d0il5bf8",
    # agregar más IDs reales del mismo equipo
]

fig, stats = lpf.analytics.plot_pass_network(
    equipo="boca-juniors",
    partidos=PARTIDOS,
    torneo="liga-profesional-argentina-2026",
)

print(f"Jugadores: {len(stats['nodes'])}")
print(f"Conexión top: {stats['top_connections'][0]}")
print(f"Partidos: {stats['matches_aggregated']}")
```

---

## Errores

| Excepción | Causa |
|-----------|-------|
| `ValueError` | `partidos` vacío, partido no involucra al equipo |
| `FileNotFoundError` | Raíz inexistente, sin eventos, o equipo/partido no encontrado |

---

## Notas

- Si un `player_id` no está en el registry, se usa el ID como etiqueta y se loguea warning.
- Referencia Soccermatics: `3_passing_networks/plot_PassNetworks.ipynb`.
