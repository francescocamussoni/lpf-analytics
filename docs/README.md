# Documentación

Guías del paquete único `lpf`. Instalación y CLI primero; después la API de análisis.

## Producto

| Guía | Contenido |
|------|-----------|
| [Instalación](instalacion.md) | Extras, Chromium, extra faltante |
| [CLI](cli.md) | Grupos `scrape` / `analyze`, selectores, códigos de salida |
| [Layout de datos](storage-layout.md) | `events/`, `raw/`, `players/` (insumo externo) |
| [Migración](migracion.md) | Tabla de equivalencias desde los paquetes anteriores |
| [Configuración](configuration.md) | Cascada de la raíz de datos y `configure()` |

## API de análisis

Cada página cubre una función: parámetros, reglas de alcance, retorno, errores y ejemplos.
Importación: `import lpf.analytics`.

| Función | Guía | Visualización |
|---------|------|---------------|
| `plot_shots` | [plot_shots.md](plot_shots.md) | Tiros en cancha, tamaño/color por xG |
| `plot_passes` | [plot_passes.md](plot_passes.md) | Flechas verde/rojo por resultado |
| `plot_pass_network` | [plot_pass_network.md](plot_pass_network.md) | Nodos = jugadores, aristas = pases |
| `plot_pass_heatmap` | [plot_pass_heatmap.md](plot_pass_heatmap.md) | KDE de zonas de origen de pase |
| `fit_xg_model` | [fit_xg_model.md](fit_xg_model.md) | LogisticRegression sobre todo el dataset |
| `plot_radar` | [plot_radar.md](plot_radar.md) | PyPizza con 8 métricas per-90 |

| Guía | Contenido |
|------|-----------|
| [Tipos de retorno](types.md) | `ShotStatsDict`, `PassStatsDict`, etc. |

## Flujo típico en notebook

```python
import lpf.analytics

# 1. Explorar tiros de un equipo en un torneo
fig, stats = lpf.analytics.plot_shots(
    equipo="river-plate",
    torneo="liga-profesional-argentina-2026",
)

# 2. Profundizar en un partido concreto
MATCH = "1cozui22l093mgdx7d0il5bf8"
fig, stats = lpf.analytics.plot_passes(
    equipo="boca-juniors",
    partido=MATCH,
    torneo="liga-profesional-argentina-2026",
)

# 3. Modelo de xG (costoso — una vez por sesión). La API no escribe el archivo;
#    lpf analyze xg-fit --output … sí lo persiste.
model, metrics = lpf.analytics.fit_xg_model(random_state=42)
fig, stats = lpf.analytics.plot_shots(
    equipo="boca-juniors",
    partido=MATCH,
    xg_model=model,
)
```

## Errores comunes

| Error | Causa | Solución |
|-------|-------|----------|
| `FileNotFoundError` con `data root` y `origin` | Raíz inexistente o sin eventos para los selectores | Revisar `--data-dir` / `LPF_DATA_ROOT` / `./data` |
| `ValueError: partido is required` | `plot_passes` sin `partido` | Pasar siempre un `source_match_id` |
| `ValueError: requires either torneo or partido` | `plot_pass_heatmap` sin alcance | Indicar torneo o partido |
| `FileNotFoundError` / equipo o torneo desconocido | Slug que no existe bajo `events/` | Revisar carpetas |
| `RuntimeError: fewer than 100 shot events` | Dataset muy chico para xG | Verificar que `events/` tenga partidos |
