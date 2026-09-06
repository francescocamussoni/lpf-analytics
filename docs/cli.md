# CLI `events_scrapper`

Interfaz de operación: `python -m events_scrapper` o el entry point `events-scrapper`.

## Comandos

### `run`

Pipeline completo o captura incremental: discover → reconcile → gaps.

```bash
python -m events_scrapper run [OPTIONS]
```

| Opción | Default | Descripción |
|--------|---------|-------------|
| `--data-dir` | `data` | Raíz de catálogo, JSON, logs y reportes |
| `--season` | — | Limita a una edición (slug de torneo) |
| `--team` | — | Slug de club objetivo; **repetible**. Sin filtro → perspectivas espejo A/B y B/A |
| `--match-url` | — | Un solo partido por URL de ficha pública |
| `--workers` | `2` | Capturas en paralelo (1–4) |
| `--delay` | `2.0` | Segundos mínimos entre aperturas de ficha |
| `-v` / `--verbose` | — | Más detalle en terminal (DEBUG) |
| `--quiet` | — | Solo WARNING y errores |

**Perspectivas**

- Sin `--team`: cada partido finalizado genera dos rutas espejo (`equipo/rival/fecha` y `rival/equipo/fecha`).
- Con `--team`: solo perspectivas donde el club listado participa.
- Con dos `--team` del mismo partido: ambas perspectivas en una sola captura.
- Idempotencia por perspectiva: si una ruta ya está `complete`, no se vuelve a descargar el feed.

**Salida en terminal:** líneas `SKIP`, `FETCH`, `OK`, `COPY` o `FAIL` con `match_id` y `team/rival`.

**Códigos de salida**

| Código | Significado |
|--------|-------------|
| 0 | Corrida terminada (`complete` o `incomplete` con gaps registrados) |
| 1 | Error de configuración o sin torneos allowlisted |
| 2 | Abortado (Ctrl+C) |
| 3 | Fallo de infraestructura (browser, SQLite, etc.) |

### `discover`

Enumera torneos allowlisted y partidos; no captura feeds.

```bash
python -m events_scrapper discover [--data-dir PATH] [--season SLUG] [--team SLUG] [-v]
```

`--team` repetible filtra qué partidos se upsertan en el catálogo.

### `status`

Resumen de cobertura y última corrida.

```bash
python -m events_scrapper status [--data-dir PATH] [--team SLUG]
```

Muestra conteos por partido y por perspectiva; con `--team`, desglose para ese club.

### `version`

```bash
python -m events_scrapper version
```

## Reportes y logs

Cada corrida escribe:

- `data/logs/{run_id}.jsonl` — trazas estructuradas
- `data/reports/{run_id}.md` — resumen con conteos de partidos y **Perspectivas** (vistas, saltadas, intentadas, completas, parciales, faltantes)

Los JSON `complete` existentes no se sobrescriben.

## Ejemplos

```bash
# Un club
python -m events_scrapper run --season liga-profesional-argentina-2025 --team rosario-central

# Clásico explícito (ambos clubes)
python -m events_scrapper run --season liga-profesional-argentina-2025 \
  --team rosario-central --team banfield

# Liga completa (dual automático)
python -m events_scrapper run --season liga-profesional-argentina-2025 --workers 2 --delay 2
```
