# Eventos por año, torneo y jornada

## Problema

Un partido de la Liga Profesional se guarda hoy así:

```text
events/liga-profesional-argentina-2025/{equipo}/{rival}/2025-03-14/{match_id}.events.json
raw/liga-profesional-argentina-2025/{equipo}/{rival}/2025-03-14/{match_id}.matchevent.json
```

El slug del sitio es el año entero. Apertura y clausura no se distinguen. La última carpeta es el día del partido, no la fecha del torneo. En un mismo año hay dos cruces contra el mismo rival, y un cruce de eliminatoria puede sumar un tercero.

Además, cada partido se guarda dos veces en `events/` (una carpeta por club) y otras dos en `raw/` con el JSON de Scoresway. Analítica solo lee `events/`. El JSON de Scoresway pesa casi lo mismo y el catálogo lo exige para marcar el partido como completo.

## `raw/` fue un error

`raw/` duplica datos que ya tienen otro lugar. No se vuelve a escribir nada ahí.

Para no volver a bajar un partido alcanzan `catalog.sqlite` y el `.events.json`. El catálogo guarda qué partidos se descubrieron y cuáles están `complete`. Si el `.events.json` de un `complete` sigue en disco, la corrida siguiente no abre Scoresway.

La migración es la única pasada que lee los `.matchevent.json` que ya están. El `.events.json` viejo no trae `stage.name` ni `week`, y sin eso no se puede armar la carpeta nueva. Cuando el archivo nuevo quedó escrito, ese `.matchevent.json` se borra.

Los planteles no pasan por el catálogo. El archivo es `players/players_{año}.json`. `scrape squads` y `scrape birthdays` leen y escriben ese archivo. No hace falta `raw/squads/`.

Analítica no abre `catalog.sqlite`. Lee `events/` y `players/`.

## Términos

El **JSON de Scoresway** es la respuesta que llega al abrir la ficha de un partido. Hoy se persiste como `{match_id}.matchevent.json`. Adentro, `matchInfo` trae:

- `tournamentCalendar.name`: el año (`"2025"`, `"2026"`).
- `stage.name`: el tramo del campeonato.
- `week`: el número de fecha, cuando el partido es de fase regular. En eliminatorias viene vacío.

Ejemplos reales de `stage.name` en los 2010 partidos ya bajados:

| `stage.name` | Año en el que aparece |
|---|---|
| `1st Phase`, `2nd Phase` | 2025 |
| `Apertura`, `Clausura` | 2026 |
| esos nombres más ` - 8th Finals`, ` - Quarter-finals`, ` - Semi-finals`, ` - Final` | el mismo año, en la ronda correspondiente |

En ese corpus todos los nombres entran en la tabla de abajo. No esperamos un partido que no se pueda clasificar. La regla de error queda por si Scoresway manda un nombre nuevo.

## Layout

Cada partido finalizado se escribe dos veces, una por club. El contenido de los eventos es el mismo. Cambia `storage_perspective` para que cada archivo diga de qué club es la carpeta.

```text
events/{año}/{torneo}/{equipo}/{rival}/{jornada}/{match_id}.events.json
```

Ejemplo: San Lorenzo contra Riestra, fecha 14 del apertura 2025:

```text
events/2025/apertura/san-lorenzo/deportivo-riestra/fecha-14/{match_id}.events.json
events/2025/apertura/deportivo-riestra/san-lorenzo/fecha-14/{match_id}.events.json
```

No se escribe `{match_id}.matchevent.json`. El JSON de Scoresway se usa en memoria al capturar, y en la migración se lee el archivo que ya está en disco. `players/` y `crests/` siguen por año. `raw/` deja de existir como lugar donde se guarda algo: ni el partido ni el plantel.

El `.events.json` guarda `anio`, `torneo`, `jornada` y `kickoff_date`. También guarda el texto original de Scoresway: `stage_name` (`stage.name`, por ejemplo `1st Phase` o `Apertura - 8th Finals`) y `week` (el número de fecha, o `null` en eliminatorias). La analítica y el dibujo no los leen. Sirven por si más adelante hacen falta, sin volver a guardar el JSON entero. El día del partido queda dentro del archivo. `provenance` guarda la URL de la ficha y el momento de la captura. No guarda ruta ni hash de un `.matchevent.json`.

`año` sale de `tournamentCalendar.name`.

`torneo` sale del prefijo de `stage.name`:

| Prefijo | Carpeta |
|---|---|
| `Apertura`, `1st Phase` | `apertura` |
| `Clausura`, `2nd Phase` | `clausura` |

`jornada` sale del sufijo, después de ` - `:

| Sufijo | Carpeta |
|---|---|
| ninguno, con `week` numérico | `fecha-NN`, con dos dígitos. En este corpus `week` va de 1 a 16 |
| `8th Finals` | `octavos` |
| `Quarter-finals` | `cuartos` |
| `Semi-finals` | `semifinal` |
| `Final` | `final` |

Un número de `week` se escribe con al menos dos dígitos: `5` y `05` son `fecha-05`. Las eliminatorias de este corpus no traen `week`. La carpeta es la ronda.

Si el prefijo no está en la tabla, el sufijo no está en la tabla, o la fase regular no trae un `week` numérico, el partido no se escribe. La corrida anota el id y el `stage.name`, y sigue con el resto. Si el JSON de Scoresway llega sin lista de eventos, se escribe igual el `.events.json` con cobertura `partial`.

## Catálogo

`catalog.sqlite` sigue siendo la lista de partidos descubiertos: id, URL, equipos, estado, y si ya se capturaron. Un partido que todavía no se bajó no tiene archivo. El catálogo hace falta para eso.

Un partido capturado está `complete` cuando su `.events.json` está en disco. No hace falta un `.matchevent.json`. En la próxima corrida, un `complete` no se vuelve a bajar. `raw_path` y `raw_sha256` dejan de consultarse. Las columnas pueden quedar en la tabla, vacías.

## Selectores

Scrape y analyze usan los mismos flags. El slug `liga-profesional-argentina-2025` deja de ser un argumento. Por dentro, la captura de un año sigue abriendo el calendario de ese año en Scoresway.

| Flags | Qué entra |
|---|---|
| ninguno | Todo lo guardado |
| `--anio 2025` | Apertura y clausura de ese año, fase regular y eliminatorias |
| `--anio 2025 --torneo apertura` | Solo ese torneo, fase regular y eliminatorias |
| `--torneo` sin `--anio` | Error |

`--torneo` acepta `apertura` o `clausura`. En scrape, `--anio 2025 --torneo apertura` descarga el año y descarta los partidos cuyo `stage.name` es `2nd Phase` o `Clausura` antes de escribir. `--equipo` sigue limitando qué clubes se capturan.

Para un partido, analyze usa `--anio`, `--equipo`, `--rival` y, si hace falta, `--fecha`. `--fecha` es el nombre de la carpeta: `fecha-05`, `octavos`, `cuartos`, `semifinal`, `final`. Un entero (`5`) equivale a `fecha-05`.

Sin `--fecha`:

- Si hay un solo partido de fase regular contra ese rival, se usa ese.
- Si no hay ninguno, el error dice que no hay fase regular y lista las rondas que sí existen.
- Si hay más de una jornada regular, el error pide `--fecha`.

Si la carpeta pedida no existe, o tiene más de un `match_id`, es un error. No se elige uno solo.

`--partido` sigue siendo el id de Scoresway. No se combina con `--rival` ni con `--fecha`.

Los comandos de un equipo (`shots`, `radar`, heatmap sin rival) siguen la tabla de flags. Ahí las eliminatorias entran siempre: no hay forma de pedir un torneo sin ellas. Los comandos de un cruce (`pass-map`, `pass-network`, `shot-map` contra un rival) usan año, club y rival. `--fecha` solo hace falta cuando el cruce de fase regular no es único. `--jugador`, `--umbral` y `--output` no cambian de rol.

Analítica solo camina el árbol nuevo. No lee `events/liga-profesional-argentina-{año}/…`.

## API de analítica y dibujo

El refactor incluye las funciones públicas de `lpf.analytics`, no solo los flags de la CLI. La CLI les reenvía los mismos argumentos.

Hoy un cruce se pide así:

```python
plot_pass_map_player(
    "san-lorenzo",
    torneo="liga-profesional-argentina-2025",
    rival="deportivo-riestra",
    fecha="2025-04-20",
    jugador="...",
)
```

Pasa a esto:

```python
plot_pass_map_player(
    "san-lorenzo",
    anio=2025,
    torneo="apertura",
    rival="deportivo-riestra",
    fecha="fecha-14",
    jugador="...",
)
```

`torneo` deja de ser el slug del sitio. Vale `apertura` o `clausura`, y exige `anio`. `fecha` deja de ser el día: es `fecha-14`, `octavos`, `cuartos`, `semifinal` o `final`. Sin `fecha`, si hay un solo partido de fase regular contra ese rival, se usa ese. Las mismas reglas de error de la sección Selectores valen en Python.

Entran `analyze_*` y `plot_*` que hoy reciben `torneo` o `fecha` para elegir partidos: tiros, pases, radar, mapas de tiros, mapa de pases, red de pases, heatmaps y las variantes de xT. Un análisis de equipo sigue la cascada: sin `anio` entra todo, con `anio` entran los dos torneos, con `anio` y `torneo` entra ese torneo con las eliminatorias.

El código que dibuja la cancha, los colores y las formas queda igual. Esas funciones reciben eventos que ya se cargaron y no buscan carpetas. Si un título muestra el día del partido, pasa a mostrar la jornada (`fecha 14`, `octavos`). `kickoff_date` sigue dentro del JSON y no se usa para encontrar el archivo.

## Datos que ya están en disco

Hay 2010 pares de 2025 y 2026 en el layout viejo, dos por partido (una carpeta por club). El `.events.json` viejo no tiene `stage.name` ni `week`. El `.matchevent.json` sí.

Orden:

1. Cambiar captura, catálogo y analítica al árbol nuevo.
2. Volver a bajar 10 partidos con `lpf scrape events --match-url`, una ficha por partido. El árbol viejo no se mueve en este paso. Cada partido escribe las dos copias de `.events.json` y no escribe `.matchevent.json`. Hasta que corra la migración, analítica solo ve estos archivos nuevos.
3. Si esos 10 cierran, `lpf scrape migrate` recorre el resto leyendo los `.matchevent.json` locales. Scoresway no se abre.

La migración, por cada par viejo: lee el JSON de Scoresway, escribe el `.events.json` nuevo, actualiza la ruta en el catálogo y recién ahí borra el `.events.json` viejo y el `.matchevent.json`. Si no se puede clasificar o no se puede escribir, el par viejo queda y el partido se reporta. Un fallo no frena al resto.

`lpf scrape squads` escribe solo `players/players_{año}.json`. No escribe `raw/squads/players_{año}.json`. `lpf scrape birthdays` sigue enriqueciendo ese archivo con las fechas de nacimiento y no escribe `raw/squads/club/`. Los escudos leen el plantel desde `players/players_{año}.json`. Al terminar la migración se borra `data/raw/squads/` aunque algún partido haya quedado sin mover. Un `.matchevent.json` de un partido que no se pudo clasificar sí se queda.

Si el `.events.json` nuevo ya existe y está `complete`, no se reescribe. El par viejo igual se borra. Así los 10 de la prueba se saltean y no quedan duplicados en el árbol viejo.

## Prueba de los 10 partidos

Los tests automáticos cubren la tabla de `stage.name`, el catálogo sin `.matchevent.json`, los selectores y un partido de mentira en el árbol viejo. Los fixtures de analítica que hoy usan `torneo/equipo/rival/YYYY-MM-DD/` pasan al árbol nuevo.

Después se vuelven a bajar estos partidos. La prueba pasa si las diez carpetas de la tabla existen, también la copia con los clubes al revés, un análisis de uno de esos cruces encuentra el partido, y no apareció un `.matchevent.json` nuevo. Si una carpeta no coincide, no se migra.

| Partido | Id | `stage.name` | Carpeta |
|---|---|---|---|
| San Lorenzo–Riestra, 2025-04-20, `week` 14 | `1tkkqc5e0on0nsl1yiltzzmz8` | `1st Phase` | `2025/apertura/san-lorenzo/deportivo-riestra/fecha-14` |
| San Lorenzo–Riestra, 2025-10-31, `week` 14 | `3l0m678e98a8ts4szmqxtwopg` | `2nd Phase` | `2025/clausura/san-lorenzo/deportivo-riestra/fecha-14` |
| San Lorenzo–Tigre, 2025-05-10 | `38asd6qkymrl48k9bscte5444` | `1st Phase - 8th Finals` | `2025/apertura/san-lorenzo/tigre/octavos` |
| Barracas–Gimnasia, 2025-12-01 | `cwjm90bsgj1u34u12pcgqjwno` | `2nd Phase - Quarter-finals` | `2025/clausura/barracas-central/gimnasia-la-plata/cuartos` |
| San Lorenzo–Platense, 2025-05-25 | `8g7n5p912po4xx7tpyko4ig44` | `1st Phase - Semi-finals` | `2025/apertura/san-lorenzo/platense/semifinal` |
| Estudiantes–Racing, 2025-12-13 | `19dgxfj1l7x2tl64zf0grf5sk` | `2nd Phase - Final` | `2025/clausura/estudiantes/racing-club/final` |
| San Lorenzo–Riestra, 2026-03-25, `week` 12 | `i7ar1dkhvcwpxmkyks65ib6c` | `Apertura` | `2026/apertura/san-lorenzo/deportivo-riestra/fecha-12` |
| San Lorenzo–Riestra, 2026-10-11, `week` 12 | `2655sdqcgg45aeeyv8dp7alg4` | `Clausura` | `2026/clausura/san-lorenzo/deportivo-riestra/fecha-12` |
| San Lorenzo–River, 2026-05-10 | `bj2mtv5f0b2h14qflx6xdruvo` | `Apertura - 8th Finals` | `2026/apertura/san-lorenzo/river-plate/octavos` |
| Belgrano–River, 2026-05-24 | `bp0ccrxqxu5redr643xbsa9ec` | `Apertura - Final` | `2026/apertura/belgrano/river-plate/final` |

## Fuera de alcance

- Años o competencias que no sean esta Liga Profesional con apertura y clausura. No hay corpus de eso.
- Reescribir `players/` o `crests/`. Esos directorios siguen. Lo que sale es la copia bajo `raw/`.
- Un flag para sacar las eliminatorias de un análisis de equipo.
- Elegir solo un partido cuando la carpeta tiene más de un `match_id`.
