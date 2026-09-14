# `plot_passes`

Mapa de pases de un **único partido**: flechas desde el origen al destino, coloreadas por resultado.

```python
fig, stats = lpf.analytics.plot_passes(
    equipo: str,
    partido: str,
    *,
    torneo: str | None = None,
)
```

---

## Parámetros

| Parámetro | Requerido | Descripción |
|-----------|-----------|-------------|
| `equipo` | Sí | Slug del equipo |
| `partido` | **Sí** | `source_match_id` del partido |
| `torneo` | No | Ayuda a desambiguar si el ID aparece en varios torneos |
| `jugador` | No | Opta `player_id` o `matchName`/apellido; filtra a los pases de ese jugador |

---

## Reglas de scope

**Solo partido.** No existe agregación por torneo o temporada.

Si `partido` es `None` o vacío:

```
ValueError: partido is required for plot_passes — pass maps are restricted to single-match scope
```

Con `jugador`, solo se grafican los pases **de ese jugador** en el partido.

---

## Retorno

### Figura

- **Título**: `Pases — {club}` (nombre de plantilla) o `Pases — {jugador}`.
- **Subtítulo**: competencia legible y fecha del partido (`8 feb 2025`). No incluye el `match_id`.
- **Verde**: pase completado.
- **Rojo**: pase fallido.
- Origen: `(x, y)` del evento; destino: qualifiers Opta 72/73 (`end_x`, `end_y`) traducidos a StatsBomb.

### `PassStatsDict`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `total_passes` | `int` | Total de pases intentados |
| `completed` | `int` | Pases exitosos |
| `completion_rate` | `float` | `completed / total_passes` (0.0–1.0) |
| `avg_length_yards` | `float` | Longitud media en yardas |
| `progressive_passes` | `int` | Pases que avanzan ≥10 yardas hacia el arco rival (x=120) |
| `jugador_id` | `str \| None` | ID Opta si se filtró por jugador |
| `jugador_name` | `str \| None` | Nombre display si se filtró por jugador |

---

## Ejemplo

```python
import lpf.analytics

lpf.analytics.configure()

MATCH_ID = "1cozui22l093mgdx7d0il5bf8"  # Boca vs Gimnasia Mendoza 2026-09-05

fig, stats = lpf.analytics.plot_passes(
    equipo="boca-juniors",
    partido=MATCH_ID,
    torneo="liga-profesional-argentina-2026",
    jugador="Cavani",  # o el player_id de Opta
)

print(f"{stats['total_passes']} pases, {stats['completion_rate']:.1%} precisión")
print(f"Pases progresivos: {stats['progressive_passes']}")

fig.savefig("passes_boca.png", dpi=150)
```

---

## Cómo encontrar un `partido_id`

Navegar en el filesystem:

```
data/events/liga-profesional-argentina-2026/
  boca-juniors/gimnasia-mendoza/2026-09-05/
    1cozui22l093mgdx7d0il5bf8.events.json
                              └─ este es el partido_id
```

O leer `source_match_id` del JSON del partido.

---

## Errores

| Excepción | Causa |
|-----------|-------|
| `ValueError` | Falta `partido`, equipo desconocido, partido no involucra al equipo |
| `FileNotFoundError` | Raíz inexistente, sin eventos, o equipo/partido no encontrado |

---

## Notas de adaptación Opta

- StatsBomb expone `pass.end_location` y `pass.outcome`; Opta usa qualifiers 72/73 y outcome derivado del evento.
- Solo se grafican pases del `equipo` indicado (filtrado por `team_id` del partido).
- Referencia Soccermatics: `2_plotting_passes/plot_PlottingPasses.ipynb`.
