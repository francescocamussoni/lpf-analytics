# Layout de almacenamiento

Raíz por defecto: `data/` en el directorio de trabajo. Se cambia con `--data-dir`,
`lpf.configure(data_root=…)` o `LPF_DATA_ROOT`.

```text
data/
├── events/            # JSON normalizado (lo lee el análisis)
├── players/           # planteles JSONP — `scrape squads`; fechas: `scrape birthdays`
├── crests/            # escudos por slug — los escribe `lpf scrape crests`
├── catalog.sqlite     # catálogo incremental de partidos (privado de la ingesta)
├── logs/              # JSONL por corrida
└── reports/           # Markdown de resumen por corrida
```

El análisis **solo** lee `events/` (y `players/` cuando hay nombres de jugador). No abre
`catalog.sqlite` ni `crests/` en esta versión. Analítica no lee el árbol
`liga-profesional-argentina-{año}`.

## Lo que escribe la ingesta

| Ruta | Contenido | Productor |
|------|-----------|-----------|
| `events/` | Entrega `{match_id}.events.json` | `lpf scrape events` |
| `players/` | JSONP `players_{año}.json` para `PlayerRegistry` (`dateOfBirth` lo añade `birthdays`) | `lpf scrape squads` + `lpf scrape birthdays` |
| `crests/` | `{slug}.{ext}` (marca del club, con transparencia si la fuente la trae) | `lpf scrape crests` |
| `catalog.sqlite` | Partidos, perspectivas y corridas de **eventos** | `lpf scrape events` / `discover` |
| `logs/` | Trazas estructuradas `{run_id}.jsonl` | scrape |
| `reports/` | Resumen Markdown `{run_id}.md` | scrape (incl. squads/crests/birthdays) |

### Patrón canónico

```text
events/{año}/{torneo}/{equipo}/{rival}/{jornada}/{match_id}.events.json
```

| Segmento | Significado |
|----------|-------------|
| `año` | Año del calendario |
| `torneo` | `apertura` o `clausura` |
| `equipo` | Club “dueño” de la perspectiva |
| `rival` | Oponente |
| `jornada` | `fecha-NN` (dos dígitos), `octavos`, `cuartos`, `semifinal` o `final` |
| `match_id` | Identificador estable en la fuente (`source_match_id`) |

La jornada distingue cruces repetidos del mismo par. No se escribe `{match_id}.matchevent.json`.

### Slugs de club

Minúsculas, sin tildes, espacios → guiones. Misma regla que los slugs de torneo. Si dos clubes
colisionan, se agrega el sufijo `-{id_contestant}` de la fuente.

Ejemplo: `Rosario Central` → `rosario-central`.

### Perspectivas espejo

Partido Rosario Central vs Banfield, sin filtro `--equipo`:

```text
events/2025/apertura/rosario-central/banfield/fecha-05/{id}.events.json
events/2025/apertura/banfield/rosario-central/fecha-05/{id}.events.json
```

Hay dos copias por partido, una por club. El contenido de eventos es el mismo. Cambia
`storage_perspective`. Los JSON `complete` existentes no se sobrescriben.

### JSON de entrega

Cada `{match_id}.events.json` incluye metadatos del partido (`anio`, `torneo`, `jornada`,
`kickoff_date`, equipos, marcador), array `events`, `provenance` (URL de la ficha y momento
de la captura), `coverage` / `coverage_reason` cuando la corrida los materializó, y
opcionalmente `storage_perspective`.

Analítica no lee el árbol `liga-profesional-argentina-{año}`.

## `players/` — planteles (apoyo)

Los escribe **`lpf scrape squads`**, no `scrape events`. `lpf scrape birthdays` **enriquece** el
mismo JSONP con `dateOfBirth` observado en la ficha de club (Teams); no crea el archivo si
no existía y no escribe `age`. Un `scrape squads` posterior pisa el plantel y las fechas se
pierden hasta otra corrida `birthdays`. Son dimensión de club/jugador, no la
serie de eventos del partido. El análisis solo **lee** estos archivos (nombres / ids); no los
escribe.

```text
players/players_{año}.json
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
crests/{slug}.png   # ej. rosario-central.png  (igual que events/{año}/{torneo}/rosario-central/)
```

`scrape events` no escribe `players/` ni `crests/` ni fechas de club. No versionar el corpus: `data/` está en
`.gitignore` (salvo `data/.gitkeep`).
