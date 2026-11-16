# Documentación

Guías del paquete único `lpf`. Instalación y CLI primero; después la API de análisis.

## Producto

| Guía | Contenido |
|------|-----------|
| [Instalación](instalacion.md) | Extras, Chromium, extra faltante |
| [CLI](cli.md) | Grupos `scrape` / `analyze`, selectores, códigos de salida |
| [Layout de datos](storage-layout.md) | `events/`, `raw/`, `players/`, `crests/` |
| [Migración](migracion.md) | Tabla de equivalencias desde los paquetes anteriores |
| [Configuración](configuration.md) | Cascada de la raíz de datos y `configure()` |

## API de análisis

Cada página cubre una función: parámetros, reglas de alcance, retorno, errores y ejemplos.
Importación: `import lpf.analytics`.

| Función | Guía |
|---------|------|
| `analyze_shots` | [analyze_shots.md](analyze_shots.md) (stats; no dibuja) |
| `plot_shot_map_vs_rival` / `plot_shot_map_player` | [analyze_shot_map.md](analyze_shot_map.md) |
| `analyze_passes` | [analyze_passes.md](analyze_passes.md) (stats; no dibuja) |
| `plot_pass_map_player` | [analyze_pass_map.md](analyze_pass_map.md) |
| `plot_pass_network` | [analyze_pass_network_viz.md](analyze_pass_network_viz.md) |
| `plot_pass_heatmap` | [analyze_pass_heatmap_viz.md](analyze_pass_heatmap_viz.md) |
| `plot_danger_pass_heatmap` | [analyze_danger_pass_heatmap.md](analyze_danger_pass_heatmap.md) |
| `analyze_pass_network` | [analyze_pass_network.md](analyze_pass_network.md) (stats; no dibuja) |
| `analyze_pass_heatmap` | [analyze_pass_heatmap.md](analyze_pass_heatmap.md) (stats KDE; no dibuja) |
| `fit_xg_model` | [fit_xg_model.md](fit_xg_model.md) |
| `fit_plus_minus` | [fit_plus_minus.md](fit_plus_minus.md) — método: [plus_minus.md](plus_minus.md) |
| `analyze_plus_minus_player` | [analyze_plus_minus_player.md](analyze_plus_minus_player.md) |
| `analyze_plus_minus_ranking` | [analyze_plus_minus_ranking.md](analyze_plus_minus_ranking.md) |
| `analyze_radar` | [analyze_radar.md](analyze_radar.md) |
| `analyze_radar_player` | [analyze_radar_player.md](analyze_radar_player.md) |
| `plot_radar_player` | [analyze_player_radar_viz.md](analyze_player_radar_viz.md) |
| `analyze_match_momentum` / `plot_match_momentum` | [match_momentum.md](match_momentum.md) |

| Guía | Contenido |
|------|-----------|
| [Tipos de retorno](types.md) | `ShotStatsDict`, `ShotMapResultDict`, `PassMapResultDict`, `PassNetworkResultDict`, `PassHeatmapResultDict`, etc. |

## Flujo típico

```python
import lpf.analytics

stats = lpf.analytics.analyze_shots(
    equipo="river-plate",
    anio=2026,
    torneo="clausura",
)

MATCH = "1cozui22l093mgdx7d0il5bf8"
pass_stats = lpf.analytics.analyze_passes(
    equipo="boca-juniors",
    partido=MATCH,
    anio=2026,
    torneo="clausura",
)

model, metrics = lpf.analytics.fit_xg_model(random_state=42)
shot_stats = lpf.analytics.analyze_shots(
    equipo="boca-juniors",
    partido=MATCH,
    xg_model=model,
)
```

## Errores comunes

| Error | Causa | Solución |
|-------|-------|----------|
| `FileNotFoundError` con `data root` y `origin` | Raíz inexistente o sin eventos para los selectores | Revisar `--data-dir` / `LPF_DATA_ROOT` / `./data` |
| `ValueError: partido is required` | `analyze_passes` sin `partido` | Pasar siempre un `source_match_id` |
| `ValueError: requires either torneo or partido` | `analyze_pass_heatmap` sin alcance | Indicar torneo o partido |
| `ValueError` de combinación / fecha | `plot_shot_map_*` o `analyze shot-map` con selectores mezclados | Vs rival: `--rival` + `--fecha`; jugador: `--jugador` solo |
| `ValueError` / Typer (flag faltante) | `analyze pass-map` sin `--torneo` / `--equipo` / `--rival` / `--fecha` / `--jugador` | Los cinco son obligatorios; no hay `--partido` |
| `ValueError` / Typer (flag faltante) | `analyze pass-network` sin `--torneo` / `--equipo` / `--rival` / `--fecha` | Los cuatro del cruce son obligatorios; no hay `--partido` ni `--jugador` |
| `ValueError` rival XOR fecha | `pass-heatmap` / `danger-pass-heatmap` con solo `--rival` o solo `--fecha` | Ambos juntos (cruce) o ninguno (torneo) |
| `FileNotFoundError` / equipo o torneo desconocido | Slug que no existe bajo `events/` | Revisar carpetas |
| `RuntimeError: fewer than 100 shot events` | Dataset muy chico para xG | Verificar que `events/` tenga partidos |
