# Heatmap de pases (`plot_pass_heatmap`)

Mapa de calor de **orígenes de pase de juego abierto** de un club, en un **cruce**
o en un **torneo**. Completados y fallidos. No escribe archivos.

[`analyze_pass_heatmap`](analyze_pass_heatmap.md) / `lpf analyze heatmap` siguen
siendo **solo estadísticas** (total + pico KDE) por torneo y/o id de partido,
**sin** figura ni bines.

```python
result = lpf.analytics.plot_pass_heatmap(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    bins_x: int = 6,
    bins_y: int = 5,
    jugadores: bool = False,
)
```

CLI: `lpf analyze pass-heatmap` ([cli.md](cli.md)). Extra `analytics`.
No hay `--partido` ni `--jugador`.

## Alcance

- **Cruce**: `anio` + `torneo` (`apertura` o `clausura`) + `equipo` + `rival`. `fecha` es la jornada (`fecha-12`, `octavos`, …) y hace falta si hay más de una jornada regular.
- **Fase**: `anio` + `torneo` + `equipo`, sin rival.
- Uno de `rival`/`fecha` sin el otro → `ValueError`.

`scope`: `"club-match"` o `"club-tournament"`. `kind`: `"passes"`.

## Orientación

- Cruce: local ataca a la izquierda (`x` → `105−x`); visitante a la derecha.
- Torneo: **siempre ataque a la derecha** (coordenadas canónicas, sin espejo de local).

El color de las celdas es la paleta **primaria del club pedido**, no `HOME_COLOR` /
`AWAY_COLOR` ni los colores completado/fallido del mapa de pases.

## Recorte

Entran pases del club de **juego abierto** con origen `located` (mismo
`from_set_piece` que el mapa de pases). El destino no es obligatorio.
Balón parado y pases del rival no entran ni como “sin ubicación”.
Origen no ubicable → aviso `N sin ubicación`.

## Grilla

`bins_x` (a lo largo) y `bins_y` (a lo ancho), enteros ≥ 1. Default **6×5**.
Cada celda muestra el recuento de orígenes. Debajo del pie hay una **escala de
color** horizontal (0 → máximo por celda), en la paleta del club.

A la derecha, un barplot de jugadores es **opcional** (`jugadores=True`). Default
`False`. El encabezado, la cancha y la escala de color quedan centrados en el
heatmap; el barplot no los desplaza.

## Retorno

[`PassHeatmapResultDict`](types.md): `figure`, `scope`, `kind`, `bins_x`, `bins_y`,
`total_passes`, `matches_aggregated`, `sin_ubicacion`, `coverage`,
`cobertura_incompleta`. La API **no** llama `savefig`.
