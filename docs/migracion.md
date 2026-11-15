# Migración al paquete `lpf`

Corte limpio: no hay alias de importación ni del comando anterior. Esta página es la única
documentación versionada que nombra los paquetes viejos.

## Distribución y comando

| Antes | Ahora |
|-------|--------|
| Distribución `events-scrapper` 0.1.0 | Distribución `lpf` 0.2.0 |
| Distribución `lpf_analytics` 0.1.0 | (absorbida en `lpf`) |
| `pip install -e .` (raíz, solo scrape) | `pip install -e ".[scraping]"` |
| `pip install -e lpf_analytics/` | `pip install -e ".[analytics]"` |
| Comando `events-scrapper` | Comando `lpf` |
| `python -m events_scrapper …` | `python -m lpf scrape …` |

Desinstalá las distribuciones viejas del mismo entorno para no mezclar comandos:

```powershell
pip uninstall events-scrapper lpf-analytics lpf_analytics -y
pip install -e ".[all]"
```

## Importaciones

| Antes | Ahora |
|-------|--------|
| `import events_scrapper` | `import lpf.scraping` |
| `import lpf_analytics` | `import lpf.analytics` |
| `lpf_analytics.configure(…)` | `lpf.configure(…)` o `lpf.analytics.configure(…)` |
| `lpf_analytics.plot_shots(…)` | `lpf.analytics.analyze_shots(…)` (stats; no dibuja) |
| `from lpf_analytics import ShotStatsDict` | `from lpf.analytics import ShotStatsDict` |

Los `analyze_*` públicos devuelven stats (sin figuras). El mapa de tiros nuevo es
`plot_shot_map_vs_rival` / `plot_shot_map_player` (`lpf analyze shot-map`).

## CLI de recolección

| Antes | Ahora |
|-------|--------|
| `events-scrapper discover` | `lpf scrape discover` |
| `events-scrapper run` | `lpf scrape events` (antes también `lpf scrape run`) |
| `events-scrapper status` | `lpf scrape status` |
| `events-scrapper version` | `lpf --version` |
| `--season` | `--torneo` |
| `--team` | `--equipo` |
| `--data-dir` | `--data-dir` (global, antes del grupo) |

```powershell
# Antes
events-scrapper run --season liga-profesional-argentina-2026 --team rosario-central

# Ahora
lpf scrape events --anio 2026 --torneo apertura --equipo rosario-central
```

## CLI de análisis

No había comando de análisis en el paquete viejo. Equivalencias de API → subcomando:

| API | Subcomando |
|-----|------------|
| `analyze_shots` | `lpf analyze shots` |
| `analyze_passes` | `lpf analyze passes` |
| `analyze_pass_network` | `lpf analyze network` |
| `analyze_pass_heatmap` | `lpf analyze heatmap` |
| `analyze_radar` | `lpf analyze radar` |
| `fit_xg_model` | `lpf analyze xg-fit` (escribe `{data_root}/models/xg.joblib`) |
| `plot_shot_map_vs_rival` / `plot_shot_map_player` | `lpf analyze shot-map` (`--output` guarda PNG) |

`fit_*` no escribe su archivo. La CLI `*-fit` y un sí a la pregunta lo hacen desde `lpf.analytics.models.store`. `--output` de un PNG sigue en `shot-map`.

## Configuración de datos

| Antes | Ahora |
|-------|--------|
| Scrape: `--data-dir` / default `./data` | Misma cascada para **ambos** dominios |
| Análisis: solo `LPF_DATA_ROOT` o `configure()` | `--data-dir` > `LPF_DATA_ROOT` > `./data` |
| `Modules/LigaArgentina/data/` | Una raíz (p. ej. `./data` o `LPF_DATA_ROOT`) |
| `config/competitions.yml` | Recurso empaquetado `lpf.scraping.resources` |
| `EnvironmentError` si no había `configure()` | `configure()` es opcional; sin datos → `FileNotFoundError` con ruta y origen |

Los JSON ya recolectados en el layout canónico
`events/{torneo}/{equipo}/{rival}/{fecha}/{id}.events.json` se leen sin re-captura.

## Tests y documentación

| Antes | Ahora |
|-------|--------|
| `pytest tests/unit` (scrape) y `pytest` dentro de `Modules/` | `python -m pytest tests` |
| README de la raíz + `Modules/README.md` | [README](../README.md) único |
| `Modules/docs/` | [docs/](README.md) en la raíz |

## Repositorio

El directorio `Modules/` desaparece al cerrar esta unificación. No dejes imports ni rutas que
apunten ahí.
