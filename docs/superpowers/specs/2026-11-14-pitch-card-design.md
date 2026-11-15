# Lámina de cancha

## Problema

Cinco dibujos arman la misma lámina a mano: shot map (partido y jugador), pass map, pass network, pass heatmap y la cadena de action xT. Cada uno crea su `GridSpec`, instancia `mplsoccer.Pitch` y, salvo la cadena, escribe los nombres del gutter en `x = -7.5` y `x = 112.5`, `y = 34`.

Esos números salen de la cancha de 105×68 con un pad de 8 m: `-7.5 = -(8 - 0.5)`, `112.5 = 105 + 7.5`, `34 = 68 / 2`. El heatmap usa otro pad (18 m a la izquierda, 14 m a la derecha) y aun así escribe en `-7.5` y `112.5`. Cambiar el gutter hoy es tocar cinco sitios.

`shot_map.py` quedó como cajón. Pass map, pass network, pass heatmap, las barras y action xT importan privados de ahí (`plot_x`, `_league_line`, los sellos, `_new_shot_map_axes`). Pass network y el heatmap además importan `_draw_attack_direction` desde pass map.

Las marcas de cada plot ya están en una función propia y pasan a ser la zona `content`. Las barras de xT (posición y action) ya entran por `draw_ranked_bars`. El radar es otra geometría. Esas dos quedan afuera de la lámina.

## Decisión

Una `PitchCard` recibe un layout y una zona por banda. Cada zona es un objeto con `render(target)`. El layout es un objeto con `build()`, porque crea los ejes antes de que exista un target. No hay registry y no hay una clase base de "tipo de plot".

```python
figure = (
    PitchCard(StandardPitchLayout())
    .side_left(Sideline(away_name))
    .side_right(Sideline(home_name))
    .title(PassMapTitle(data))
    .content(PassMapArrows(data))
    .foot(PassMapFooter(data))
    .figure()
)
```

`Sideline` es la única zona compartida. Título, marcas, pie y panel son clases del módulo del plot. Comparten un dataclass con los mismos datos que hoy recibe el `_draw_*` de esa lámina. `ShotMarks` es la excepción: los dos shot maps dibujan el mismo scatter, y los dos la usan.

La API pública no cambia. `ShotMap.vs_rival`, `ShotMap.player`, `PassMap.player`, `PassNetwork.club`, `PassHeatmap.fixture`, `PassHeatmap.tournament`, `PassHeatmap.club` y `plot_action_xt_chain` siguen devolviendo los mismos result dicts. Quién ocupa cada lado tampoco cambia.

## Módulos

| Módulo | Responsabilidad |
|---|---|
| `viz/pitch.py` | `make_pitch` parametrizado. `plot_x` y `plot_y` viven acá. |
| `viz/pitch_layout.py` | `PitchFrame`, `Gutter`, `StandardPitchLayout`, `HeatmapPitchLayout`, `ChainPitchLayout`. |
| `viz/pitch_card.py` | `ZoneTarget`, `PitchZone`, `Sideline`, `PitchCard`. |
| `viz/chrome.py` | Línea de liga, sellos, flecha de ataque, venue del club y el resumen de cobertura de un partido. |
| Módulo de cada plot | Dataclass, clases de zona y la composición de la card. |

`viz/hbar.py`, `viz/player_radar.py` y la superficie de `viz/xt.py` no se modifican, salvo el import de la línea de liga en `hbar.py`, que pasa a `chrome.py`. `make_pitch()` sin argumentos sigue siendo el de hoy (`line_zorder=0.9`, pads 8 / 8 / 0.5 / 0.5, `line_alpha=0.85`). La superficie de xT sigue pasando `line_zorder=2`.

## Layout

`build()` devuelve un `PitchFrame`: `figure`, `ax_head`, `ax_pitch`, `ax_foot`, `pitch`, `ax_panel` (o `None`) y `gutter` (o `None`).

`make_pitch` acepta, además de `line_zorder`, `pad_left`, `pad_right`, `pad_top`, `pad_bottom` y `line_alpha`. Los tres layouts lo llaman. Desaparecen `_heatmap_pitch`, `_chain_pitch` y las funciones `_new_*_axes`.

`StandardPitchLayout` y `HeatmapPitchLayout` arman la figura con un helper privado de tres bandas. La cadena no lo usa: su grilla está anidada y tiene márgenes propios.

### `StandardPitchLayout`

Shot map (los dos), pass map y pass network.

- Figura `(10.5, 9.5)`, fondo `PITCH_BACKGROUND`.
- `GridSpec` de 3×1, `height_ratios=[0.2, 1.0, 0.36]`, `hspace=0.06`.
- Cabecera y pie: límites 0–1, ejes apagados, mismo fondo.
- `make_pitch(pad_left=8, pad_right=8, pad_top=0.5, pad_bottom=0.5, line_zorder=0.9, line_alpha=0.85)`.
- `ax_panel` es `None`.
- Gutter calculado desde el pad: `left_x = -(pad_left - 0.5)`, `right_x = PITCH_LENGTH + (pad_right - 0.5)`, `y = PITCH_WIDTH / 2`. Con el pad de 8 m eso es `-7.5`, `112.5` y `34`. Rotación 90 a la izquierda y 270 a la derecha.

### `HeatmapPitchLayout(panel: bool = False)`

- Sin panel: figura `(10.5, 9.5)` y la misma grilla de 3×1.
- Con panel: figura `(13.8, 9.5)`, `GridSpec` de 3×2, `height_ratios` iguales, `width_ratios=[3.55, 1.0]`, `hspace=0.06`, `wspace=0.06`. Cabecera y pie ocupan la columna 0. El pitch ocupa `[1, 0]`. El panel ocupa `[1, 1]` y usa el fondo de la lámina.
- `make_pitch(pad_left=18, pad_right=14, pad_top=0.5, pad_bottom=0.5, line_zorder=5, line_alpha=0.95)`.
- El gutter no sale del pad. Es el fijo `Gutter(-7.5, 112.5, 34)`, con las mismas rotaciones. Los nombres de un partido quedan donde están hoy.

### `ChainPitchLayout`

- Figura `(12.5, 7.8)`.
- `GridSpec` exterior de 3×1, `height_ratios=[0.16, 1.0, 0.12]`, `hspace=0.02`, márgenes `left=0.02`, `right=0.98`, `top=0.97`, `bottom=0.03`.
- Cada fila es un `subgridspec` de 1×2, `width_ratios=[3.1, 1.0]`, `wspace=0.03`.
- `ax_head` es la celda izquierda de arriba, `ax_pitch` la izquierda del medio, `ax_panel` la derecha del medio, `ax_foot` la izquierda de abajo. Las celdas derecha de arriba y de abajo no son ejes.
- Cabecera, panel y pie: límites 0–1, ejes apagados, fondo de la lámina.
- `make_pitch(pad_left=1, pad_right=1, pad_top=0.3, pad_bottom=0.3, line_zorder=2, line_alpha=0.85)`.
- `gutter` es `None`. Esta lámina no lleva nombres al costado.

## Card

`PitchCard(layout)` guarda el layout. `side_left`, `side_right`, `title`, `content`, `foot` y `panel` guardan una zona y devuelven la card. Llamar dos veces a la misma ranura lanza `ValueError` (`"PitchCard.title was already set"`, y el mismo texto con el nombre de la ranura). Llamar cualquier ranura después de `figure()` lanza `"PitchCard is already built"`.

`figure()` construye una sola vez. Una segunda llamada lanza `"PitchCard.figure() was already called"`.

Antes de dibujar exige:

- `title`, `content` y `foot`. Si falta alguna, un solo `ValueError`: `"PitchCard is missing title, content"` con las que falten, en ese orden.
- `panel` está seteado exactamente cuando `ax_panel` no es `None`. Si no, `"PitchCard panel does not match the layout"`.
- `side_left` y `side_right` van los dos o ninguno. Si va uno solo, `"PitchCard side_left and side_right are set together"`.
- Si hay lados y `gutter` es `None`, `"PitchCard sides need a gutter"`.

Esas cuatro comprobaciones corren en ese orden. `render` no se envuelve: una excepción de matplotlib sale tal cual.

El orden de dibujo es `content`, `side_left`, `side_right`, `title`, `foot`, `panel`, salteando las ranuras vacías. Los lados van después de las marcas para quedar encima de un mesh del mismo z-order.

### Target

`ZoneTarget` tiene `ax`, y opcionalmente `pitch`, `x`, `y` y `rotation`.

| Ranura | `ax` | `pitch` | `x`, `y`, `rotation` |
|---|---|---|---|
| `title` | cabecera | no | no |
| `content` | pitch | sí | no |
| `foot` | pie | no | no |
| `panel` | panel | no | no |
| lado | pitch | no | sí, los del `Gutter` de ese lado |

### `Sideline`

Recibe el texto y, opcionales, `zorder` y `clip_on`. Escribe en el eje del target con `ha="center"`, `va="center"`, color blanco, `SIDELINE_SIZE` y `FONT_FAMILY`, y la rotación que trajo el target. Si `zorder` o `clip_on` no se pasaron, no se mandan a `text`. El heatmap de un partido pasa `zorder=6` y `clip_on=True`. El resto no pasa ninguno de los dos.

## Zonas por lámina

Cada módulo se queda con una función privada que arma el dataclass y compone la card. Los argumentos de ese dataclass son los que hoy recibe el `_draw_*` de esa lámina. Ese `_draw_*` se va: el cuerpo de las marcas, del título y del pie pasa a `render` de su zona. La orientación (`plot_x` / `plot_y`) sigue ocurriendo al preparar los datos, antes de la card.

| Lámina | Layout | Zonas |
|---|---|---|
| Shot map partido | `StandardPitchLayout` | `ShotMapVsRivalTitle`, `ShotMarks`, `ShotMapVsRivalFoot`. Izquierda: local. Derecha: visita. |
| Shot map jugador | `StandardPitchLayout` | `ShotMapPlayerTitle`, `ShotMarks`, `ShotMapPlayerFoot`. Izquierda: `"Como local"`. Derecha: `"Como visitante"`. |
| Pass map | `StandardPitchLayout` | `PassMapTitle`, `PassMapArrows`, `PassMapFoot`. Izquierda: visita. Derecha: local. |
| Pass network | `StandardPitchLayout` | `PassNetworkTitle`, `PassNetworkMarks`, `PassNetworkFoot`. Izquierda: visita. Derecha: local. |
| Pass heatmap | `HeatmapPitchLayout(panel=jugadores)` | `PassHeatmapTitle`, `PassHeatmapMesh`, `PassHeatmapFoot`. Con jugadores, `HeatmapPlayerBars` en el panel. Lados solo cuando el scope es `club-match`, visita a la izquierda y local a la derecha, con `zorder=6` y `clip_on=True`. |
| Cadena action xT | `ChainPitchLayout` | `ChainTitle`, `ChainMarks`, `ChainFoot`, `ChainMetrics` en el panel. Sin lados. |

El título del heatmap sigue eligiendo sus alturas según sea danger o pases, y según haya línea de fixture. El pie de cada lámina sigue siendo el de hoy: leyenda de tiros, flecha de ataque, colorbar, leyenda de la cadena. Esa variación vive dentro de `render`. La card no la conoce.

`HeatmapPlayerBars` no pasa por `draw_ranked_bars`. Sigue siendo la barra lateral de conteos.

## `chrome.py`

Estos helpers salen de `shot_map.py` y de pass map, pierden el guion bajo, y conservan la firma y el comportamiento. Los usan las zonas y, en el caso de la línea de liga, también `hbar.py`.

- `league_line`
- `stamp_incomplete_coverage`
- `stamp_unlocated`
- `attack_direction`
- `club_venue`
- `summary_from_meta`
- `cobertura_incompleta`

`plot_x` y `plot_y` se mueven a `pitch.py`. `shot_map.py` los reexporta, junto con `format_legend_count`, `format_legend_pair` y `format_official_score`, que ya reexporta desde `style.py`. Esos nombres siguen en `__all__`.

Después del cambio, `pass_map`, `pass_network`, `pass_heatmap`, `hbar` y `action_xt` no importan `lpf.analytics.viz.shot_map`.

## Errores que se quedan donde están

La card no valida partidos. Siguen en el método público los `ValueError` de venue ausente, equipo que no juega ese partido y fecha inválida. Un sello de "sin ubicación" con conteo 0 sigue sin dibujar nada, como hoy.

## Tests

Los tests de gramática, smoke e integración de estas láminas son el contrato de comportamiento: textos, leyendas, escudos, orientación de los eventos y result dicts. Si uno falla porque el dibujo perdió algo de eso, se corrige el dibujo. Si falla porque importaba un símbolo que se movió y no se reexporta, se actualiza el import. `plot_x` y `plot_y` se siguen pudiendo importar desde `shot_map`.

Se agregan tests de unidad, sin datos de partido:

- `StandardPitchLayout` publica gutter `-7.5`, `112.5`, `34` y `ax_panel is None`. El `xlim` del pitch es el de `make_pitch()` con el pad de 8 m.
- `HeatmapPitchLayout(panel=False)` publica el gutter fijo `-7.5`, `112.5`, `34`. El `xlim` del pitch es el de `make_pitch(pad_left=18, pad_right=14)`. Con `panel=True` hay `ax_panel`.
- `ChainPitchLayout` tiene `ax_panel`, `gutter is None`, y la figura mide 12.5 por 7.8.
- `PitchCard.figure()` falla con los mensajes de arriba cuando falta una zona obligatoria, el panel no coincide con el layout, los lados no son un par, hay lados sin gutter, se pisa una ranura o se llama `figure()` dos veces.
- Un `Sideline` queda en las coordenadas que publicó el layout.
- El fuente de `pass_map.py`, `pass_network.py`, `pass_heatmap.py`, `hbar.py` y `action_xt.py` no importa `lpf.analytics.viz.shot_map`.

La superficie de xT sigue llamando `make_pitch(line_zorder=2)`. Esos tests no se tocan. Tampoco los de barras ni los del radar: ningún test importa `league_line` desde `shot_map`.

## Fuera de alcance

- Un registry de tipos de plot.
- Unificar las barras de xT con las barritas del heatmap.
- Mover el radar a esta lámina.
- Cambiar de lado el nombre de un equipo, o mover los rótulos del heatmap a `-17.5` y `118.5`.
- Cambiar la firma pública o el contenido de los result dicts.
