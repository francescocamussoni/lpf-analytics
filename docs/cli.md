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

## `lpf scrape`

Extra `scraping`. Torneos allowlisted: recurso empaquetado en `lpf.scraping.resources`
(`competitions.yml`), no un archivo suelto en el repo.

### `discover`

Enumera torneos y partidos; no captura feeds.

```powershell
lpf scrape discover [--torneo SLUG] [--equipo SLUG]
```

`--equipo` repetible filtra qué partidos se upsertan en el catálogo.

### `run`

Captura incremental: discover → huecos → feed `matchevent`.

```powershell
lpf scrape run [--torneo SLUG] [--equipo SLUG] [--match-url URL] [--workers N] [--delay SEG]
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

`run` no captura planteles ni escudos. Esas son acciones de apoyo aparte (`squads`, `crests`).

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
bueno. `scrape run` no dispara esta acción.

Progreso stderr: `FETCH` / `OK` / `FAIL squads {año}`.

### `crests`

Ingesta de **apoyo**: mismas Season, imágenes de club tamaño medio (no fotos de jugador, no
screenshot de página). Escribe `crests/{slug}.{ext}`. No escribe `players/` ni `events/`.

```powershell
lpf scrape crests [--torneo SLUG_O_AÑO] [--delay SEG] [--refresh]
```

| Opción | Default | Descripción |
|--------|---------|-------------|
| `--torneo` | todas las Season | Igual que `squads` |
| `--delay` | `2.0` | Pausa entre cambios de temporada |
| `--refresh` | off | Pisa escudos ya presentes; sin él, `SKIP` si el archivo existe |

Progreso stderr: `FETCH` / `SKIP` / `OK` / `FAIL crest {slug}`.

## `lpf analyze`

Extra `analytics`. Las funciones de API **no** escriben disco; `--output` persiste la figura (o
el modelo, en `xg-fit`) en esta capa.

| Subcomando | API | Selectores |
|------------|-----|------------|
| `shots` | `plot_shots` | `--equipo` obligatorio; `--torneo` / `--partido` / `--jugador` / `--incluir-rival` opcionales |
| `passes` | `plot_passes` | `--equipo` y `--partido` obligatorios; `--torneo` / `--jugador` opcionales |
| `network` | `plot_pass_network` | `--equipo` y `--partido` (repetible); `--torneo` opcional |
| `heatmap` | `plot_pass_heatmap` | `--equipo` más `--torneo` y/o `--partido` |
| `radar` | `plot_radar` | `--torneo` obligatorio; `--equipo` resalta un club |
| `xg-fit` | `fit_xg_model` | `--random-state` (default 42); `--output` guarda el estimador |

```powershell
lpf analyze shots --equipo rosario-central --torneo liga-profesional-argentina-2026 --output shots.png
lpf analyze passes --equipo rosario-central --partido 1cozui22l093mgdx7d0il5bf8 --output passes.png
lpf analyze xg-fit --output xg_model.joblib
```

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
lpf --json analyze radar --torneo liga-profesional-argentina-2026 --output radar.png
```

El documento incluye `command`, `status`, `data_root` (`path` + `origin`), `selectors` y
`result`. Con `--output`, también la ruta del artefacto.

## Ejemplos

```powershell
# Un club
lpf scrape run --torneo liga-profesional-argentina-2026 --equipo rosario-central --workers 1

# Ambos clubes de un partido
lpf scrape run --torneo liga-profesional-argentina-2026 --equipo rosario-central --equipo banfield

# Liga completa (espejos automáticos)
lpf scrape run --torneo liga-profesional-argentina-2026 --workers 2 --delay 2

# Planteles y escudos (apoyo; no sustituyen scrape run)
lpf scrape squads
lpf scrape crests

# Análisis sin repetir la ruta (usa LPF_DATA_ROOT o ./data)
lpf analyze radar --torneo liga-profesional-argentina-2026 --output radar.png
```
