# Configuración

Antes de analizar, el paquete tiene que resolver una raíz de datos que contenga `events/`
(y, si usás nombres de jugador, `players/`). `configure()` es **opcional**.

## Cascada

1. Argumento explícito: `lpf.configure(data_root=…)` o flag `--data-dir`
2. Variable de entorno `LPF_DATA_ROOT`
3. Default `./data` relativo al directorio de trabajo

```python
import lpf
import lpf.analytics

# Opción A — explícito (relativo o absoluto; no hardcodear una máquina)
lpf.configure(data_root="data")

# Opción B — entorno (plantilla: `.env.example` en la raíz del repo)
#   PowerShell:  $env:LPF_DATA_ROOT = ".\data"
lpf.analytics.configure()  # no-op; la cascada ya leyó el entorno o el default

stats = lpf.analytics.analyze_shots(equipo="boca-juniors")
```

`lpf.analytics.configure(data_root=…)` es el mismo atajo: fija el nivel *explicit*.
Si `data_root` es `None`, no cambia nada.

Existencia: no se valida al configurar. El loader del análisis exige que la raíz exista y
tenga eventos; si falla, lanza `FileNotFoundError` con la ruta y el origen
(`explicit` / `environment` / `default`). La ingesta, en cambio, crea la raíz al correr.

Inspección:

```python
import lpf

resolution = lpf.core.config.get_data_root()
print(resolution.path, resolution.origin)
```

## Layout esperado

```text
data/
├── events/
│   └── {torneo}/
│       └── {equipo}/
│           └── {rival}/
│               └── {YYYY-MM-DD}/
│                   └── {partido_id}.events.json
├── players/                 # `lpf scrape squads` (+ `scrape birthdays` para dateOfBirth)
│   ├── players_2025.json
│   └── players_2026.json
├── crests/                  # `lpf scrape crests` (mismo slug que events/{equipo}/)
│   └── rosario-central.png
└── raw/
    └── squads/              # crudo del feed planteles; no lo lee el análisis
        ├── players_2026.json
        └── club/            # payloads de ficha (`scrape birthdays`); no lo lee el análisis
            └── 2026/
```

Detalle: [storage-layout.md](storage-layout.md).

### Campos del envelope JSON

- `source_match_id` → valor de `partido` en la API y `--partido` en la CLI
- `season_slug` → valor de `torneo`
- `kickoff_date`, `home_team`, `away_team`

### Slugs

Usar exactamente los nombres de carpeta: `boca-juniors`, `river-plate`,
`liga-profesional-argentina-2026`, …

## Caché interna

`DataLoader`, `PlayerRegistry` y `TeamRegistry` son singletons en memoria. Los eventos de un
partido se cargan una vez por proceso. El descubrimiento de archivos se cachea por prefijo
(`events/`, un torneo, o `events/{torneo}/{equipo}/`): un análisis de un club no recorre el
resto del árbol. Para forzar recarga, reiniciá el kernel o el proceso.

## Checklist de primera ejecución

1. `pip install -e ".[analytics]"` (o `".[all]"`)
2. Tener `events/` bajo la raíz resuelta (recolectar con `lpf scrape events` o copiar un árbol ya
   capturado). Nombres de jugador: `lpf scrape squads` (o copiar `players_{año}.json`).
   Fechas de nacimiento en el plantel: `lpf scrape birthdays` (requiere el JSON de squads;
   un `squads` posterior puede borrar las fechas). Escudos: `lpf scrape crests` (opcional).
3. Opcional: `LPF_DATA_ROOT` o `lpf.configure("data")`
4. Smoke: `lpf.analytics.analyze_shots(equipo="boca-juniors")` o
   `lpf --json analyze shots --equipo boca-juniors`
