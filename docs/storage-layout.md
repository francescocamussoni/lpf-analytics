# Layout de almacenamiento

Raíz por defecto: `data/` en el directorio de trabajo. Se cambia con `--data-dir`,
`lpf.configure(data_root=…)` o `LPF_DATA_ROOT`.

```text
data/
├── events/            # JSON normalizado (lo lee el análisis)
├── raw/               # snapshot crudo (matchevent por partido; squads/ por año)
├── players/           # planteles JSONP — `scrape squads`; fechas: `scrape birthdays`
├── crests/            # escudos por slug — los escribe `lpf scrape crests`
├── catalog.sqlite     # catálogo incremental de partidos (privado de la ingesta)
├── logs/              # JSONL por corrida
└── reports/           # Markdown de resumen por corrida
```

El análisis **solo** lee `events/` (y `players/` cuando hay nombres de jugador). No abre
`catalog.sqlite`, `raw/` ni `crests/` en esta versión.

## Lo que escribe la ingesta

| Ruta | Contenido | Productor |
|------|-----------|-----------|
| `events/` | Entrega `{match_id}.events.json` | `lpf scrape events` |
| `raw/{torneo}/…` | Snapshot `{match_id}.matchevent.json` | `lpf scrape events` |
| `raw/squads/` | Cuerpo crudo `players_{año}.json` del feed squads | `lpf scrape squads` |
| `raw/squads/club/` | Payload elegido de ficha de club `{año}/{contestantId}.json` | `lpf scrape birthdays` |
| `players/` | JSONP `players_{año}.json` para `PlayerRegistry` (`dateOfBirth` lo añade `birthdays`) | `lpf scrape squads` + `lpf scrape birthdays` |
| `crests/` | `{slug}.{ext}` (marca del club, con transparencia si la fuente la trae) | `lpf scrape crests` |
| `catalog.sqlite` | Partidos, perspectivas y corridas de **eventos** | `lpf scrape events` / `discover` |
| `logs/` | Trazas estructuradas `{run_id}.jsonl` | scrape |
| `reports/` | Resumen Markdown `{run_id}.md` | scrape (incl. squads/crests/birthdays) |

### Patrón canónico

```text
events/{torneo}/{equipo}/{rival}/{fecha}/{match_id}.events.json
raw/{torneo}/{equipo}/{rival}/{fecha}/{match_id}.matchevent.json
```

| Segmento | Significado |
|----------|-------------|
| `torneo` | Slug de la edición |
| `equipo` | Club “dueño” de la perspectiva |
| `rival` | Oponente |
| `fecha` | Día del partido (`YYYY-MM-DD`) |
| `match_id` | Identificador estable en la fuente (`source_match_id`) |

La fecha evita colisiones cuando el mismo par se enfrenta más de una vez.

### Slugs de club

Minúsculas, sin tildes, espacios → guiones. Misma regla que los slugs de torneo. Si dos clubes
colisionan, se agrega el sufijo `-{id_contestant}` de la fuente.

Ejemplo: `Rosario Central` → `rosario-central`.

### Perspectivas espejo

Partido Rosario Central vs Banfield (2025-03-10), sin filtro `--equipo`:

```text
events/.../rosario-central/banfield/2025-03-10/{id}.events.json
events/.../banfield/rosario-central/2025-03-10/{id}.events.json
```

El raw es idéntico entre espejos; el delivery actualiza `provenance.raw_relpath` y
`storage_perspective` por ruta. Los JSON `complete` existentes no se sobrescriben.

### JSON de entrega

Cada `{match_id}.events.json` incluye metadatos del partido (`kickoff_date`, equipos, marcador),
array `events`, `provenance` (URL, hash del raw, ruta relativa), `coverage` /
`coverage_reason` cuando la corrida los materializó, y opcionalmente `storage_perspective`.

Árboles escritos por versiones anteriores siguen siendo legibles. Layouts no canónicos se
omitirán con un aviso al cargar.

## `players/` — planteles (apoyo)

Los escribe **`lpf scrape squads`**, no `scrape events`. `lpf scrape birthdays` **enriquece** el
mismo JSONP con `dateOfBirth` observado en la ficha de club (Teams); no crea el archivo si
no existía y no escribe `age`. Un `scrape squads` posterior pisa el plantel y las fechas se
pierden hasta otra corrida `birthdays`. Son dimensión de club/jugador, no la
serie de eventos del partido. El análisis solo **lee** estos archivos (nombres / ids); no los
escribe.

```text
players/players_{año}.json
raw/squads/players_{año}.json              # crudo del feed de Player Stats; privado de ingesta
raw/squads/club/{año}/{contestantId}.json  # payload rico de ficha de club; no lo lee el análisis
```

El año es el del desplegable Season en Player Stats (cuatro dígitos), no el slug completo del
torneo. Formato de entrega: JSONP `W<hex>(…)`. `PlayerRegistry` extrae el JSON interior
(`squad` con `contestantId` y `person[]`).

Un FAIL de captura **no pisa** un `players_{año}.json` que ya estaba bien. Un éxito de
`squads` sí reemplaza. Un éxito de `birthdays` solo si el lote aportó ≥1 `dateOfBirth` usable.

| Capacidad | Sin `players/` |
|-----------|----------------|
| Mapa de tiros, heatmap/radar/xG (stats) | Siguen funcionando |
| Filtro `jugador=` (tiros y pases) | No puede resolver nombres; hace falta el archivo del año |
| Red de pases | Los nodos caen al `player_id` y se registra un aviso |

```text
data/players/players_2025.json
data/players/players_2026.json
```

## `crests/` — escudos (apoyo)

Los escribe **`lpf scrape crests`**. El `{slug}` es el **mismo** que las carpetas de
`events/` (`slugify_team` del nombre corto / `contestantClubName`, no el oficial
`CA …`). Colisión → `-{id}` de fuente. Extensión según `Content-Type` (`.png` preferido).
Sin `--refresh`, si el archivo canónico existe se omite la descarga (`SKIP`). Un archivo
legado `ca-rosario-central.png` se **renombra** a `rosario-central.png` cuando falta el
canónico. Analytics lee `crests/{slug}.png` para los mapas.

```text
crests/{slug}.png   # ej. rosario-central.png  (igual que events/.../rosario-central/)
```

`scrape events` no escribe `players/` ni `crests/` ni fechas de club. No versionar el corpus: `data/` está en
`.gitignore` (salvo `data/.gitkeep`).
