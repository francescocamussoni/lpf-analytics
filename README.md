# events-scrapper

Pipeline CLI en Python para recolectar eventos partido a partido desde fichas públicas (hoy: Scoresway, Liga Profesional Argentina y torneos allowlisted). Captura el feed `soccerdata/matchevent` y persiste JSON crudo + normalizado bajo `data/`, con catálogo SQLite incremental por **perspectiva** `{equipo}/{rival}/{fecha}/`.

## Requisitos

- Python 3.11+
- Chromium de Playwright

## Instalación

Tras clonar, instalá el paquete editable y Chromium:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

pip install -e ".[dev]"
playwright install chromium
```

Invocación equivalente:

```bash
events-scrapper run --help       # entry point instalado
python -m events_scrapper run --help
```

## Layout de almacenamiento

Artefactos se escriben bajo perspectiva de equipo **y fecha del partido** (un mismo par team/rival puede repetirse en el torneo):

```text
data/events/{season}/{team}/{rival}/{fecha}/{match_id}.events.json
data/raw/{season}/{team}/{rival}/{fecha}/{match_id}.matchevent.json
```

Ejemplo: `data/events/liga-profesional-argentina-2025/rosario-central/platense/2025-03-10/{id}.events.json`

Detalle completo: [docs/storage-layout.md](docs/storage-layout.md).

## Uso rápido

```bash
# Descubrir partidos de la liga (opcionalmente filtrados por club)
python -m events_scrapper discover --season liga-profesional-argentina-2025 --team rosario-central -v

# Capturar solo perspectiva de un club / rival
python -m events_scrapper run --season liga-profesional-argentina-2025 --team rosario-central --workers 1

# Clásico explícito: ambas perspectivas en una captura
python -m events_scrapper run --season liga-profesional-argentina-2025 \
  --team rosario-central --team banfield --workers 1

# Liga completa: perspectivas espejo (A/B y B/A) tras una descarga por partido
python -m events_scrapper run --season liga-profesional-argentina-2025 --workers 2

# Un partido por URL
python -m events_scrapper run --match-url "https://www.scoresway.com/.../match-summary" --workers 1

# Cobertura por perspectiva y última corrida
python -m events_scrapper status
python -m events_scrapper status --team rosario-central
```

Los artefactos de corrida viven en `data/` (catálogo, JSON, logs y reportes). Ese directorio no se versiona; solo se commitea `data/.gitkeep` como marcador.

Referencia de flags y códigos de salida: [docs/cli.md](docs/cli.md).

## Tests

```bash
pytest tests/unit
```

Incluye smoke de layout, perspectivas espejo, skip incremental y reportes (`tests/unit/test_quickstart_smoke.py`).

## Comandos principales

| Comando | Descripción |
|---------|-------------|
| `discover` | Enumera torneos allowlisted y partidos en el catálogo |
| `run` | Captura gaps (`--match-url`, `--season`, `--team`) |
| `status` | Cobertura por partido y perspectiva; última corrida |

Flags comunes: `--data-dir`, `--season`, `--team` (repetible), `--workers` (1–4), `--delay`, `-v`, `--quiet`.

## Configuración

Torneos permitidos y denegados: `config/competitions.yml`.
