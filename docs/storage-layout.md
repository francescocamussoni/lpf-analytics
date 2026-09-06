# Layout de almacenamiento

Raíz por defecto: `data/` (configurable con `--data-dir`).

## Directorios

| Ruta | Contenido |
|------|-----------|
| `events/` | JSON normalizado `{match_id}.events.json` |
| `raw/` | Snapshot crudo `{match_id}.matchevent.json` |
| `catalog.sqlite` | Catálogo incremental (partidos, perspectivas, corridas) |
| `logs/` | JSONL por corrida |
| `reports/` | Markdown de resumen por corrida |

## Patrón canónico

```text
events/{season}/{team}/{rival}/{fecha}/{match_id}.events.json
raw/{season}/{team}/{rival}/{fecha}/{match_id}.matchevent.json
```

| Segmento | Significado |
|----------|-------------|
| `season` | Slug del torneo / edición |
| `team` | Club “dueño” de la perspectiva |
| `rival` | Oponente en ese partido |
| `fecha` | Día del partido (`YYYY-MM-DD`) |
| `match_id` | Identificador estable del partido en la fuente |

La fecha evita colisiones cuando el mismo par se enfrenta más de una vez en el mismo torneo.

## Slugs de club

- Minúsculas, sin tildes, espacios → guiones.
- Misma regla que slugs de torneo.
- Colisión entre clubes distintos: sufijo `-{id_contestant}` de la fuente.

Ejemplo: `Rosario Central` → `rosario-central`.

## Perspectivas espejo

Partido Rosario Central vs Banfield (2025-03-10), sin filtro `--team`:

```text
events/.../rosario-central/banfield/2025-03-10/{id}.events.json
events/.../banfield/rosario-central/2025-03-10/{id}.events.json
```

El raw es idéntico entre espejos; el delivery actualiza `provenance.raw_relpath` y `storage_perspective` por ruta.

## Catálogo

Cada perspectiva `(match_id, team, rival)` tiene fila en `match_perspectives` con rutas relativas `events/...` y `raw/...`.

## JSON de entrega

Cada `{match_id}.events.json` incluye metadatos del partido (`kickoff_date`, equipos, marcador), array `events`, `provenance` (URL, hash del raw, ruta relativa) y opcionalmente `storage_perspective`.
