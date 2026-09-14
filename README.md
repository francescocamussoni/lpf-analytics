# lpf

Paquete único para **recolectar** eventos de la Liga Profesional Argentina y **analizarlos**
(mapas de tiros y pases, redes, heatmaps, radar y modelo de xG). Un solo `pip install`, un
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
pip install -e ".[analytics]"   # figuras y modelo de xG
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
lpf scrape run --torneo liga-profesional-argentina-2026 --equipo rosario-central --workers 1

# Opcional: planteles y escudos (apoyo; no son la serie de eventos del partido)
lpf scrape squads --torneo 2026
lpf scrape crests

# Analizar lo recién escrito, sin volver a indicar la ruta
lpf analyze shots --equipo rosario-central --torneo liga-profesional-argentina-2026 --output shots.png
```

Equivalente por API (el análisis no escribe archivos; `savefig` es tuyo):

```python
import lpf.analytics

fig, stats = lpf.analytics.plot_shots(
    equipo="rosario-central",
    torneo="liga-profesional-argentina-2026",
)
fig.savefig("shots.png", dpi=150)
```

La ingesta de partidos escribe `events/` y `raw/` (`lpf scrape run`). Los planteles
(`players/`) y los escudos (`crests/`) salen de acciones de **apoyo** (`scrape squads` /
`scrape crests`), no del event-by-event. El análisis lee `players/` para nombres; no dibuja
escudos todavía. Ver [docs/storage-layout.md](docs/storage-layout.md).

## Comando `lpf`

| Grupo | Subcomandos | Extra |
|-------|-------------|-------|
| `scrape` | `discover`, `run`, `status`, `squads`, `crests` | `scraping` |
| `analyze` | `shots`, `passes`, `network`, `heatmap`, `radar`, `xg-fit` | `analytics` |

Selectores unificados: `--torneo`, `--equipo`, `--partido`. Flags globales: `--data-dir`,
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
