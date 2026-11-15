# Mapas de tiros (`plot_shot_map_*`)

Dos entradas, una gramática: partido vs rival, o un jugador en un torneo.
No escriben archivos. `analyze_shots` sigue siendo **solo estadísticas**
([`analyze_shots.md`](analyze_shots.md)).

```python
vs = lpf.analytics.plot_shot_map_vs_rival(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str,
    fecha: str | None = None,
)

player = lpf.analytics.plot_shot_map_player(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    jugador: str,
)
```

CLI: `lpf analyze shot-map` ([cli.md](cli.md)). Extra `analytics` (matplotlib + mplsoccer).

## Vs rival

Un cruce (`anio` + `torneo` `apertura`|`clausura` + `equipo` + `rival`). `fecha` es la jornada (`fecha-12`, `octavos`, `cuartos`, `semifinal`, `final`) y hace falta si hay más de una jornada regular. Ambos clubes en la misma
cancha: local ataca a la izquierda (`x → 105−x`), visitante a la derecha (`y → 68−y`). Marcador oficial
del documento de entrega (`s/d` si falta un lado). Escudos desde `crests/` por slug; si no
hay PNG, un hueco visible (nunca el de otro club).

`scope`: `"match-vs-rival"`. Leyenda: cada categoría es `(local–visitante)` con en-dash
U+2013. Totales: `total_shots_home` / `total_shots_away` (solo ubicados).

## Jugador en torneo

Solo partidos de `equipo` en `torneo`. Color y lado según local/visitante de **ese** cruce.
`scope`: `"player-tournament"`. Leyenda: un entero por categoría. Total: `total_shots`.

`jugador`: Opta `player_id` o nombre (`matchName` / apellido), igual que en `analyze_shots`.

## Qué se dibuja

Mismos remates que `analyze_shots` (Opta 13–16, sin goles en contra). Sin `x`/`y` numéricos
(`located=False`) no entran a la cancha: van a `sin_ubicacion` y un aviso `N sin ubicación`.
Ese conteo **no** suma en la leyenda.

Orden de leyenda (ES): Goles, Al arco, Palos, Bloqueados, Desviados.

Si algún partido del alcance no es `complete`, sello `cobertura incompleta`.

## Retorno

[`ShotMapResultDict`](types.md): `figure` (matplotlib), `legend`, `sin_ubicacion`,
`coverage`, `scores`, más campos según el alcance. La API **no** llama `savefig`.

```python
import lpf.analytics
import matplotlib.pyplot as plt

result = lpf.analytics.plot_shot_map_vs_rival(
    equipo="rosario-central",
    anio=2026,
    torneo="apertura",
    rival="river-plate",
    fecha="fecha-12",
)
print(result["scope"], result["legend"]["goles"])
plt.close(result["figure"])
```

## Errores

| Excepción | Condición |
|-----------|-----------|
| `FileNotFoundError` | Sin documento para ese cruce o sin eventos del club/torneo |
| `ValueError` | `torneo` sin `anio`; más de una jornada regular sin `fecha`; `jugador` mezclado con `rival`/`fecha`; jugador no resuelto; el `equipo` no juega ese partido |
