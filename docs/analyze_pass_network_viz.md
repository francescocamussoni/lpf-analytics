# Red de pases de un club (`plot_pass_network`)

Un club, un partido. Nodos del **once inicial** y aristas **no dirigidas** de pases
completados en **juego abierto** entre titulares (A→B y B→A suman el mismo peso).
No escribe archivos.

[`analyze_pass_network`](analyze_pass_network.md) / `lpf analyze network` siguen
siendo **solo estadísticas** por id de partido (`--partido` repetible), sin figura
ni umbral.

```python
result = lpf.analytics.plot_pass_network(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str,
    fecha: str | None = None,
    umbral: int = 1,
)
```

CLI: `lpf analyze pass-network` ([cli.md](cli.md)). Extra `analytics` (matplotlib + mplsoccer).
No hay `--partido` ni `--jugador`. El cruce es `anio` + `torneo` (`apertura` o `clausura`) + `equipo` + `rival`. `fecha` es la jornada (`fecha-12`, `octavos`, …) y hace falta si hay más de una jornada regular. `umbral` es un **filtro de figura**, no un selector de partido.

## Selectores

Cuatro obligatorios. El rival identifica el cruce; **no** se dibuja.

`scope`: `"club-match"`. Lee un solo `*.events.json`.

Orientación: local ataca a la izquierda (`x` y `end_x` → `105−x`), visitante a la
derecha (`y` y `end_y` → `68−y`, para que 3 y 4 no intercambien banda). Nodos y
aristas usan el color **primario del club pedido**, no `HOME_COLOR` /
`AWAY_COLOR` de los mapas vs rival.

## Qué se dibuja

Once inicial: evento `team_setup` del club, 11 ids únicos. Si no se puede resolver
el XI → `ValueError` (no hay figura).

Pase candidato (antes del umbral):

1. `type_name == "pass"` del club pedido
2. Completado (misma regla que `analyze_passes`: `outcome` ausente o `"success"`)
3. Juego abierto (`not from_set_piece`)
4. Pasador y receptor (siguiente evento del mismo club con `player_id`, saltando `out`)
   están en el XI y no son el mismo jugador
5. Ubicable: `located` y `end_x`/`end_y` presentes

Si 1–4 se cumplen y falla 5 → `sin_ubicacion` += 1 (aviso `N sin ubicación`).
Fallidos, rival, suplentes, balón parado y auto-pases **no** entran al dibujo ni a
`sin_ubicacion`.

Tras agregar pesos **por par de jugadores** (sin sentido), solo se dibujan aristas
con `weight >= umbral` (default **1**). El grosor usa min–max de esos pesos.
`umbral < 1` o no entero → `ValueError`. `total_passes` es la suma de pesos
dibujados; `n_nodes` son los extremos de esas aristas. El tamaño de nodo es
dados + recibidos en aristas dibujadas (sí cuenta el sentido de cada pase).
`centralisation_index` usa la misma fórmula que `analyze_pass_network`, pero sobre
pases **dados** de los nodos dibujados (el `308` y el `0.90` cuentan el mismo recorte).
El pie muestra `N pases – 0.90 centralización`.

Si el partido no es `complete`, sello `cobertura incompleta`.

## Retorno

[`PassNetworkResultDict`](types.md): `figure` (matplotlib), `scope`, `umbral`,
`total_passes`, `n_edges`, `n_nodes`, `centralisation_index`, `sin_ubicacion`, `coverage`,
`cobertura_incompleta`. La API **no** llama `savefig`.

```python
import lpf.analytics
import matplotlib.pyplot as plt

result = lpf.analytics.plot_pass_network(
    equipo="rosario-central",
    anio=2026,
    torneo="apertura",
    rival="river-plate",
    fecha="fecha-12",
)
print(result["scope"], result["umbral"], result["n_edges"], result["total_passes"])
plt.close(result["figure"])
```

## Errores

| Excepción | Condición |
|-----------|-----------|
| `FileNotFoundError` | Sin documento para ese cruce |
| `ValueError` | `torneo` sin `anio`; más de una jornada regular sin `fecha`; el `equipo` no juega; XI no resoluble; `umbral` inválido |
