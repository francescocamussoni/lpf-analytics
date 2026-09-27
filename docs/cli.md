# CLI `lpf`

Punto de entrada único: `lpf` o `python -m lpf`. Agrupa recolección (`scrape`) y análisis
(`analyze`) con el mismo vocabulario de selectores.

## Flags globales

Van **antes** del grupo:

```powershell
lpf [OPTIONS] scrape|analyze COMMAND …
```

| Flag | Descripción |
|------|-------------|
| `--data-dir PATH` | Fija la raíz de datos (nivel *explicit* de la cascada) |
| `--json` | Métricas y resúmenes como un único documento JSON en stdout |
| `-v` / `--verbose` | Más detalle en logs (repetible) |
| `--quiet` | Solo advertencias y errores |
| `--version` | Imprime `0.2.0` y sale 0 |
| `--help` | Ayuda del nivel actual |

Con `--json`, stdout es **solo** JSON. Progreso (`FETCH`, `SKIP`, `FAIL`), avisos y errores van
a stderr.

## Selectores

Los mismos nombres en ambos grupos (no existen `--season` ni `--team`):

| Flag | Concepto | Ejemplo |
|------|----------|---------|
| `--torneo` | Slug de edición | `liga-profesional-argentina-2026` |
| `--equipo` | Slug de club; **repetible** en scrape | `rosario-central` |
| `--partido` | `source_match_id`; repetible en `analyze network` | `1cozui22l093mgdx7d0il5bf8` |
| `--rival` | Slug del rival (`shot-map` vs rival; `pass-map`; `pass-network`; heatmaps de pases) | `away-fc` |
| `--fecha` | Día del cruce `YYYY-MM-DD` (`shot-map` vs rival; `pass-map`; `pass-network`; heatmaps de pases) | `2026-04-10` |
| `--jugador` | Opta id o nombre (`shots`, `passes`, `shot-map` jugador, `pass-map`) | `Di María` |

## `lpf scrape`

Extra `scraping`. Torneos allowlisted: recurso empaquetado en `lpf.scraping.resources`
(`competitions.yml`), no un archivo suelto en el repo.

### `discover`

Enumera torneos y partidos; no captura feeds.

```powershell
lpf scrape discover [--torneo SLUG] [--equipo SLUG]
```

`--equipo` repetible filtra qué partidos se upsertan en el catálogo.

### `events`

Captura incremental: discover → huecos → feed `matchevent`. (Antes: `lpf scrape run`.)

```powershell
lpf scrape events [--torneo SLUG] [--equipo SLUG] [--match-url URL] [--workers N] [--delay SEG]
```

| Opción | Default | Descripción |
|--------|---------|-------------|
| `--workers` | `2` | Capturas en paralelo (1–18) |
| `--delay` | `2.0` | Segundos mínimos entre aperturas de ficha |
| `--match-url` | — | Un solo partido por URL de ficha pública |

**Perspectivas**

- Sin `--equipo`: cada partido finalizado genera dos rutas espejo (`equipo/rival/fecha` y
  `rival/equipo/fecha`).
- Con `--equipo`: solo perspectivas donde el club listado participa.
- Con dos `--equipo` del mismo partido: ambas perspectivas en una sola captura.
- Idempotencia: una perspectiva `complete` no vuelve a descargar el feed.

`events` no captura planteles, fechas de club ni escudos. Esas son acciones de apoyo aparte
(`squads`, `birthdays`, `crests`) o el compositor `scrape full`.

Progreso en stderr: `SKIP`, `FETCH`, `OK`, `COPY` o `FAIL` con `match_id` y `team/rival`.

### `status`

Cobertura y última corrida.

```powershell
lpf scrape status [--torneo SLUG] [--equipo SLUG]
```

### `squads`

Ingesta de **apoyo** (no event-by-event): abre Player Stats de Liga Profesional, recorre el
desplegable Season y captura el feed `soccerdata/squads`. Escribe
`players/players_{año}.json` (JSONP que ya consume el análisis). No escribe `crests/` ni
`events/`.

```powershell
lpf scrape squads [--torneo SLUG_O_AÑO] [--delay SEG]
```

| Opción | Default | Descripción |
|--------|---------|-------------|
| `--torneo` | todas las Season del desplegable | Slug (`liga-profesional-argentina-2026`) o año (`2026`) |
| `--delay` | `2.0` | Pausa entre cambios de temporada |

`--torneo` sin un año de cuatro dígitos sale **2**. Un FAIL de un año no pisa un JSON previo
bueno. `scrape events` no dispara esta acción.

Progreso stderr: `FETCH` / `OK` / `FAIL squads {año}`.

### `crests`

Ingesta de **apoyo**: mismas Season, imágenes de club tamaño medio (no fotos de jugador, no
screenshot de página). Escribe `crests/{slug}.{ext}` con el **mismo slug** que
`events/{torneo}/{slug}/` (`contestantClubName`, no `CA …`). No escribe `players/` ni `events/`.

```powershell
lpf scrape crests [--torneo SLUG_O_AÑO] [--delay SEG] [--refresh]
```

| Opción | Default | Descripción |
|--------|---------|-------------|
| `--torneo` | todas las Season | Igual que `squads` |
| `--delay` | `2.0` | Pausa entre cambios de temporada |
| `--refresh` | off | Pisa escudos ya presentes; sin él, `SKIP` si el archivo existe |

Progreso stderr: `FETCH` / `SKIP` / `OK` / `FAIL crest {slug}`.

### `birthdays`

Ingesta de **apoyo** (tercer paso; no event-by-event): abre la pestaña Teams de cada Season,
recorre las fichas de club e intercepta el feed `soccerdata/squads` **de club** (el que trae
`dateOfBirth`). Enriquece in-place `players/players_{año}.json` que ya escribió `scrape squads`.
No crea planteles nuevos, no escribe `age`, no inventa fechas, no toca `events/`.

El flujo operativo es **tres pasos**: `scrape events` (eventos) → `scrape squads` (plantel) →
`scrape birthdays` (fechas). Un `scrape squads` posterior **puede pisar** el JSON y borrar las
fechas; hace falta volver a correr `birthdays`. `scrape events` / `squads` / `crests` no disparan
esta acción. Para encadenarlos: `lpf scrape full`.

```powershell
lpf scrape birthdays [--torneo SLUG_O_AÑO] [--equipo SLUG] [--workers N] [--delay SEG]
```

| Opción | Default | Descripción |
|--------|---------|-------------|
| `--torneo` | todas las Season del desplegable | Igual que `squads` |
| `--equipo` | todos los clubes del listado Teams | Slug de carpeta de eventos; repetible |
| `--workers` | `2` (tope efectivo 4) | Paralelismo de fichas de club |
| `--delay` | `2.0` | Pausa mínima entre arranques de ficha; también entre temporadas |

`--torneo` sin un año de cuatro dígitos sale **2**. Sin `players_{año}.json` esa edición FALLA
sin abrir Teams. Cero fechas útiles → no se pisa el JSON previo. Un FAIL de un año no borra un
JSON bueno; lote mixto (un año OK / uno FAIL) sale **0** (`run_status` incomplete).

Progreso stderr: `FETCH` / `OK` / `FAIL birthdays {año}` y `FETCH` / `OK` / `FAIL club {slug}`.

### `full`

Pipeline: `events` → `squads` → `birthdays` → `crests`. Se corta en el **primer código de
salida ≠ 0** (no en un FAIL parcial de partidos: `events` incomplete sigue saliendo 0).

```powershell
lpf scrape full [--torneo SLUG] [--equipo SLUG] [--workers N] [--delay SEG] [--refresh]
```

`--equipo` solo aplica a `events` y `birthdays`. `squads` y `crests` siguen siendo de toda la
liga. `--workers` aplica a partidos y a fichas de club (tope efectivo 4 en birthdays).
`--refresh` solo a crests. No hay `--match-url`.

Con `--json`: un envelope `command: "scrape full"`, `result.stopped_at` (paso que cortó, o
`null`) y `result.steps` con el resultado de cada paso **ejecutado**.

## `lpf analyze`

Extra `analytics`. Las funciones de API **no** escriben disco. En CLI, `--output` en
`xg-fit` persiste el pipeline; en `shot-map`, `pass-map`, `pass-network`,
`pass-heatmap`, `danger-pass-heatmap` y `player-radar` es la **única** escritura (PNG). Sin `--output`, esos comandos no crean archivos.

| Subcomando | API | Selectores |
|------------|-----|------------|
| `shots` | `analyze_shots` | Stats únicamente (no dibuja). `--equipo` obligatorio; `--torneo` / `--partido` / `--jugador` opcionales |
| `shot-map` | `plot_shot_map_vs_rival` / `plot_shot_map_player` | `--torneo` y `--equipo`. XOR: `--rival` + `--fecha`, o `--jugador`. `--output` opcional (PNG) |
| `pass-map` | `plot_pass_map_player` | `--torneo --equipo --rival --fecha --jugador` obligatorios. Sin `--partido`. `--output` opcional (PNG) |
| `pass-network` | `plot_pass_network` | `--torneo --equipo --rival --fecha` obligatorios. `--umbral` opcional (default 1; no es selector de partido). Sin `--partido` ni `--jugador`. `--output` opcional (PNG) |
| `pass-heatmap` | `plot_pass_heatmap` | `--torneo --equipo` obligatorios. `--rival` y `--fecha` juntos (cruce) o ninguno (torneo). `--bins-x` / `--bins-y` opcionales (default 6 y 5). `--jugadores` opcional (barplot). Sin `--partido` ni `--jugador`. `--output` opcional (PNG) |
| `danger-pass-heatmap` | `plot_danger_pass_heatmap` | Mismos flags que `pass-heatmap` |
| `passes` | `analyze_passes` | `--equipo` y `--partido` obligatorios; `--torneo` / `--jugador` opcionales |
| `network` | `analyze_pass_network` | Stats únicamente (no dibuja). `--equipo` y `--partido` (repetible); `--torneo` opcional |
| `heatmap` | `analyze_pass_heatmap` | `--equipo` más `--torneo` y/o `--partido` |
| `radar` | `analyze_radar` | `--torneo` obligatorio; `--equipo` opcional (selectores) |
| `player-radar` | `plot_radar_player` | `--torneo --equipo --jugador` obligatorios. Sin `--rival`/`--fecha`/`--partido`. `--output` opcional (PNG) |
| `xg-fit` | `fit_xg_model` | `--random-state` (default 42); `--output` guarda el pipeline |

```powershell
lpf --json analyze shots --equipo rosario-central --torneo liga-profesional-argentina-2026
lpf --json analyze shot-map --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival banfield --fecha 2026-03-14
lpf --json analyze shot-map --torneo liga-profesional-argentina-2026 --equipo rosario-central --jugador "Di María"
lpf --json analyze pass-map --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival banfield --fecha 2026-03-14 --jugador "Di María"
lpf --json analyze pass-network --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival banfield --fecha 2026-03-14
lpf --json analyze pass-heatmap --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival banfield --fecha 2026-03-14
lpf --json analyze danger-pass-heatmap --torneo liga-profesional-argentina-2026 --equipo rosario-central
lpf --json analyze passes --equipo rosario-central --partido 1cozui22l093mgdx7d0il5bf8
lpf analyze xg-fit --output xg_model.joblib
```

Mezclar `--jugador` con `--rival` o `--fecha` en `shot-map` sale ≠ 0 (alcance inválido).
`pass-map` exige los cinco flags a la vez. `pass-network` exige los cuatro del cruce
(sin `--jugador`). Detalle: [analyze_shot_map.md](analyze_shot_map.md),
[analyze_pass_map.md](analyze_pass_map.md),
[analyze_pass_network_viz.md](analyze_pass_network_viz.md).
Stats de red por id: [analyze_pass_network.md](analyze_pass_network.md).

Alcance por capacidad: [README de la API](README.md).

## Códigos de salida

| Código | Cuándo |
|--------|--------|
| 0 | Operación terminada con éxito (ayuda, versión, scrape o analyze OK) |
| 1 | Datos o configuración: raíz inexistente, sin eventos, cero planteles/escudos útiles, abort |
| 2 | Uso o alcance: selector obligatorio faltante, `--torneo` de apoyo sin año parseable |
| 3 | Falla de fuente en scrape (navegador, red, captura) |
| 4 | Extra no instalado (`scraping`, `analytics` o `cli`) |

El mensaje de error de raíz de datos incluye la ruta resuelta y el origen (`explicit`,
`environment` o `default`).

## JSON

```powershell
lpf --json scrape status
lpf --json scrape squads --torneo 2026
lpf --json scrape birthdays --torneo 2025 --workers 4
lpf --json analyze radar --torneo liga-profesional-argentina-2026
lpf --json analyze player-radar --torneo liga-profesional-argentina-2026 --equipo rosario-central --jugador "Malcorra"
```

El documento incluye `command`, `status`, `data_root` (`path` + `origin`), `selectors` y
`result`. Con `--output` en `xg-fit`, `shot-map`, `pass-map`, `pass-network`,
`pass-heatmap` o `danger-pass-heatmap` o `player-radar`, también la ruta de salida.

`analyze shot-map`, `analyze pass-map`, `analyze pass-network`, `analyze pass-heatmap`
`analyze danger-pass-heatmap` y `analyze player-radar` con `--json`: `result` lleva
`figure_built: true`; **no** serializa la figura. En heatmaps de pases
también `kind`, `bins_x` y `bins_y` (en `result`, no en `selectors`). En
`pass-network` también `umbral` (en `result`, no en `selectors`) y
`centralisation_index`.

## Ejemplos

```powershell
# Un club
lpf scrape events --torneo liga-profesional-argentina-2026 --equipo rosario-central --workers 1

# Ambos clubes de un partido
lpf scrape events --torneo liga-profesional-argentina-2026 --equipo rosario-central --equipo banfield

# Liga completa (espejos automáticos)
lpf scrape events --torneo liga-profesional-argentina-2026 --workers 2 --delay 2

# Pipeline completo (events → squads → birthdays → crests)
lpf scrape full --workers 4

# Planteles, fechas de nacimiento y escudos por separado
lpf scrape squads
lpf scrape birthdays --workers 4
lpf scrape crests

# Análisis sin repetir la ruta (usa LPF_DATA_ROOT o ./data)
lpf --json analyze radar --torneo liga-profesional-argentina-2026

# Mapa vs rival (sin PNG salvo --output)
lpf --json analyze shot-map --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival river-plate --fecha 2026-02-01

# Mapa de pases de un jugador en un partido (sin PNG salvo --output)
lpf --json analyze pass-map --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival river-plate --fecha 2026-02-01 --jugador "Di María"

# Red de pases del club en un partido (sin PNG salvo --output)
lpf --json analyze pass-network --torneo liga-profesional-argentina-2026 --equipo rosario-central --rival river-plate --fecha 2026-02-01
```
