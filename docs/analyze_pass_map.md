# Mapa de pases de un jugador (`plot_pass_map_player`)

Un jugador, un partido. Flechas origen→destino en juego abierto.
No escribe archivos. `analyze_passes` sigue siendo **solo estadísticas**
([`analyze_passes.md`](analyze_passes.md)).

```python
result = lpf.analytics.plot_pass_map_player(
    equipo: str,
    *,
    torneo: str,
    rival: str,
    fecha: str,
    jugador: str,
)
```

CLI: `lpf analyze pass-map` ([cli.md](cli.md)). Extra `analytics` (matplotlib + mplsoccer).
No hay `--partido`. El cruce es `torneo` + `equipo` + `rival` + `fecha` (`YYYY-MM-DD`).

## Selectores

Todos obligatorios. `jugador`: Opta `player_id` o nombre (`matchName` / apellido), igual
que en `analyze_passes`. Solo pases de ese jugador **con el club pedido** (no el rival).

`scope`: `"player-match"`. Lee un solo `*.events.json`.

Orientación de cancha: local ataca a la izquierda (`x` y `end_x` → `120−x`), visitante a
la derecha (`y` y `end_y` → `80−y`). Completado = color primario del club; fallido = secundario.

## Qué se dibuja

Pases de juego abierto con origen y destino en la cancha. Completado = misma regla que
`analyze_passes` (`outcome` ausente o `"success"`).

**Fuera del mapa** (no van a la leyenda ni a `total_passes`):

- Balón parado (`from_set_piece`: córner, saque de banda, falta, etc.)
- Pases del rival
- Sin origen o sin destino (`located=False` o falta `end_x`/`end_y`) → `sin_ubicacion`
  y aviso `N sin ubicación`

`analyze_passes` **sí** cuenta los pases de balón parado; el mapa no.

Leyenda (ES): Completados, Fallidos. Paleta del club pedido (`primary` / `secondary`).

Si el partido no es `complete`, sello `cobertura incompleta`.

## Retorno

[`PassMapResultDict`](types.md): `figure` (matplotlib), `legend` (`completados` /
`fallidos`), `total_passes`, `sin_ubicacion`, `coverage`, `cobertura_incompleta`,
`jugador_id`, `jugador_name`. La API **no** llama `savefig`.

```python
import lpf.analytics
import matplotlib.pyplot as plt

result = lpf.analytics.plot_pass_map_player(
    equipo="home-fc",
    torneo="pass-map-torneo",
    rival="away-fc",
    fecha="2026-06-10",
    jugador="player-pass-map-001",
)
print(result["scope"], result["legend"]["completados"], result["total_passes"])
plt.close(result["figure"])
```

## Errores

| Excepción | Condición |
|-----------|-----------|
| `FileNotFoundError` | Sin documento para ese cruce |
| `ValueError` | Fecha inválida; más de un cruce ese día; jugador no resuelto; el `equipo` no juega ese partido |
