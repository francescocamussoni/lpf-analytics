# Layout de almacenamiento

Raíz por defecto: `data/` en el directorio de trabajo. Se cambia con `--data-dir`,
`lpf.configure(data_root=…)` o `LPF_DATA_ROOT`.

```text
data/
├── events/            # JSON normalizado (lo lee el análisis)
├── raw/               # snapshot crudo del feed (privado de la ingesta)
├── players/           # planteles — insumo externo, ver abajo
├── catalog.sqlite     # catálogo incremental (privado de la ingesta)
├── logs/              # JSONL por corrida
└── reports/           # Markdown de resumen por corrida
```

El análisis **solo** lee `events/` (y `players/` cuando hay nombres de jugador). No abre
`catalog.sqlite` ni `raw/`.

## Lo que escribe la ingesta

| Ruta | Contenido |
|------|-----------|
| `events/` | Entrega `{match_id}.events.json` |
| `raw/` | Snapshot `{match_id}.matchevent.json` |
| `catalog.sqlite` | Partidos, perspectivas y corridas |
| `logs/` | Trazas estructuradas `{run_id}.jsonl` |
| `reports/` | Resumen Markdown `{run_id}.md` |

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

## `players/` — insumo externo

**La ingesta no produce esta capa.** No hay captura de planteles en `lpf scrape`. Los archivos
se obtienen por fuera del pipeline y se colocan a mano bajo la misma raíz de datos:

```text
players/players_{año}.json
```

Formato: JSONP con envoltorio `W<hex>(…)`. `PlayerRegistry` extrae el JSON interior y resuelve
`matchName` / `player_id` (Opta).

| Capacidad | Sin `players/` |
|-----------|----------------|
| Mapas de tiros y pases, heatmap, radar, xG | Siguen funcionando |
| Filtro `jugador=` (tiros y pases) | No puede resolver nombres; hace falta el archivo del año |
| Red de pases | Los nodos caen al `player_id` y se registra un aviso |

Colocar, por ejemplo:

```text
data/players/players_2025.json
data/players/players_2026.json
```

No versionar el corpus: `data/` está en `.gitignore` (salvo `data/.gitkeep`).
