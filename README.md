# lpf

Paquete único para **recolectar** eventos de la Liga Profesional Argentina y **analizarlos**
(tiros, pases, redes, heatmaps, radar, mapas de tiros y modelo de xG). Un solo `pip install`, un
solo comando `lpf`, una sola raíz de datos.

Si venís de una instalación anterior, leé [docs/migracion.md](docs/migracion.md).

## Requisitos

- Python 3.11+
- Chromium de Playwright, **solo** si vas a recolectar (`lpf scrape …`)

## Instalación

```powershell
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

pip install -e ".[all]"
playwright install chromium     # omitir si solo analizás datos ya recolectados
```

Por dominio, sin el stack del otro:

```powershell
pip install -e ".[analytics]"   # stats, mapas de tiros y modelo de xG
pip install -e ".[scraping]"    # descubrimiento y captura
```

Detalle de extras, Chromium y el extra `dev`: [docs/instalacion.md](docs/instalacion.md).

## Ciclo recolectar → analizar

La raíz de datos se resuelve en este orden: `--data-dir` (o `lpf.configure`) → variable
`LPF_DATA_ROOT` → `./data` en el directorio de trabajo.

```powershell
# Opcional: fijar la raíz para ambos dominios
$env:LPF_DATA_ROOT = ".\data"

# Recolectar perspectivas de un club
lpf scrape events --torneo liga-profesional-argentina-2026 --equipo rosario-central --workers 1

# Opcional: planteles, fechas de nacimiento y escudos (o `lpf scrape full`)
lpf scrape squads --torneo 2026
lpf scrape birthdays --torneo 2026 --workers 4
lpf scrape crests

# Analizar lo recién escrito, sin volver a indicar la ruta
lpf --json analyze shots --equipo rosario-central --torneo liga-profesional-argentina-2026
```

Equivalente por API (el análisis no escribe archivos):

```python
import lpf.analytics

stats = lpf.analytics.analyze_shots(
    equipo="rosario-central",
    torneo="liga-profesional-argentina-2026",
)
print(stats["total_shots"], stats["xg_sum"])
```

La ingesta de partidos escribe `events/` y `raw/` (`lpf scrape events`). Los planteles
(`players/`), las fechas de nacimiento en ese JSON (`scrape birthdays`) y los escudos
(`crests/`) salen de acciones de **apoyo**, no del event-by-event. Un `scrape squads`
posterior puede pisar las fechas. El análisis lee `players/` para nombres. Ver [docs/storage-layout.md](docs/storage-layout.md).

## Comando `lpf`

| Grupo | Subcomandos | Extra |
|-------|-------------|-------|
| `scrape` | `discover`, `events`, `status`, `squads`, `crests`, `birthdays`, `full` | `scraping` |
| `analyze` | `shots`, `shot-map`, `passes`, `network`, `heatmap`, `radar`, `xg-fit` | `analytics` |

Selectores unificados: `--torneo`, `--equipo`, `--partido`; `shot-map` también `--rival` /
`--fecha` o `--jugador`. Flags globales: `--data-dir`,
`--json`, `-v` / `--verbose`, `--quiet`, `--version`.

Referencia: [docs/cli.md](docs/cli.md). Guías por función: [docs/README.md](docs/README.md).

## Tests

```powershell
pip install -e ".[all,dev]"
python -m pytest tests -q
```

Una sola invocación cubre núcleo, ingesta y análisis. Sin `LPF_DATA_ROOT`, los casos que
necesitan un corpus real se omiten; el resto usa fixtures versionadas.

## Documentación

| Guía | Contenido |
|------|-----------|
| [docs/instalacion.md](docs/instalacion.md) | Extras y Chromium |
| [docs/cli.md](docs/cli.md) | Grupos, selectores y códigos de salida |
| [docs/storage-layout.md](docs/storage-layout.md) | `events/`, `raw/`, `players/`, `crests/` |
| [docs/migracion.md](docs/migracion.md) | Equivalencias desde los paquetes anteriores |
| [docs/README.md](docs/README.md) | API de análisis por función |
