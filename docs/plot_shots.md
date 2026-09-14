# `plot_shots`

Mapa de tiros en cancha con estadísticas agregadas y estimación de xG por tiro.

```python
fig, stats = lpf.analytics.plot_shots(
    equipo: str,
    *,
    torneo: str | None = None,
    partido: str | None = None,
    jugador: str | None = None,
    incluir_rival: bool = False,
    xg_model: BaseEstimator | None = None,
)
```

---

## Parámetros

| Parámetro | Requerido | Descripción |
|-----------|-----------|-------------|
| `equipo` | Sí | Slug del equipo (ej. `"boca-juniors"`) |
| `torneo` | No | Slug de temporada; filtra a un torneo |
| `partido` | No | `source_match_id`; filtra a un partido |
| `jugador` | No | Opta `player_id` o `matchName`/apellido; filtra a ese jugador |
| `incluir_rival` | No | Grafica también los remates del rival, espejados y en otro color |
| `xg_model` | No | Modelo sklearn de `fit_xg_model()`; si es `None`, usa fórmula distancia+ángulo |

---

## Qué cuenta como remate

Solo los cuatro tipos de intento de Opta:

| Evento Opta | `outcome` | Al arco |
|-------------|-----------|---------|
| Miss | `"miss"` | no |
| Post (palo) | `"post"` | no |
| Attempt Saved | `"saved"` | sí |
| Attempt Saved + bloqueado | `"blocked"` | no |
| Goal | `"goal"` | sí |

Los **goles en contra** se excluyen (quedan marcados con `outcome="own_goal"` en el evento pero no entran ni en `total_shots` ni en `goals`). Atajadas del arquero, intercepciones y despejes **no** son remates.

---

## Reglas de scope

| `torneo` | `partido` | Scope | `stats["scope"]` |
|----------|-----------|-------|------------------|
| `None` | `None` | Todos los torneos del equipo | `"team"` |
| set | `None` | Un torneo completo | `"tournament"` |
| set / `None` | set | Un partido | `"match"` |
| cualquiera | cualquiera + `jugador` | Mismo scope pero solo eventos del jugador | `"player-team"`, `"player-tournament"` o `"player-match"` |

`equipo` siempre es obligatorio (define de qué equipo son los eventos). `jugador` filtra dentro de ese scope.

---

## Filtro por jugador

```python
# Por Opta player_id (campo "id" en players_{año}.json)
fig, stats = lpf.analytics.plot_shots(
    equipo="boca-juniors",
    torneo="liga-profesional-argentina-2026",
    jugador="10o1hoqqgn4qhq37gr4wk56vo",
)

# Por matchName o apellido (case-insensitive)
fig, stats = lpf.analytics.plot_shots(
    equipo="boca-juniors",
    partido="1cozui22l093mgdx7d0il5bf8",
    jugador="Gho",
)
```

`stats["jugador_id"]` y `stats["jugador_name"]` indican el jugador resuelto. Si el nombre es ambiguo en el scope, lanza `ValueError` con las opciones.

---

## Retorno

### Figura

- Cancha StatsBomb (120×80) vía `mplsoccer`.
- **Título**: en un partido, `{equipo} vs {rival}` con nombres de club (plantillas), no slugs. Los escudos de `{data_root}/crests/{slug}.png` se dibujan a los lados cuando existen. Con `jugador`, el título es `Tiros — {nombre}`.
- **Subtítulo**: competencia legible (`liga-profesional-argentina-2025` → `Liga Profesional Argentina 2025`) y, en un partido, la fecha (`8 feb 2025`). Nunca el `match_id`.
- **`equipo` siempre ataca hacia la derecha**, en primer y segundo tiempo por igual. Opta ya entrega las coordenadas en el marco de ataque del equipo que ejecuta el evento, así que no hace falta invertir por período.
- Con `incluir_rival=True`, los remates del rival se espejan hacia el arco izquierdo.
- **Color = equipo**: azul el equipo analizado, naranja el rival.
- **Forma = resultado**: estrella (gol), círculo lleno (al arco), rombo (al palo), círculo vacío (desviado), cruz (bloqueado). Los resultados en los que la pelota no llegó al arco se dibujan sin relleno.
- **Tamaño = xG**.
- Los marcadores se apilan por resultado, no por orden cronológico: gol > al arco > al palo > desviado > bloqueado. Así un remate bloqueado tardío nunca tapa un gol.
- La leyenda tiene dos filas. La primera es la clave de color (cuadrados) con el **nombre del club** (o `Rivales` si el scope agrega varios oponentes) y el total de tiros; la segunda lista cada resultado con su cantidad, por ejemplo `Gol (7)  Al arco (7)  Al palo (1)  Desviado (11)  Bloqueado (11)`. Las entradas de resultado se generan desde `shot_markers`, así que toda forma dibujada aparece documentada.
- Si no hay tiros en el scope, muestra *"No data"* en el centro.

### `ShotStatsDict`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `total_shots` | `int` | Cantidad de tiros |
| `on_target` | `int` | Tiros al arco |
| `goals` | `int` | Goles |
| `xg_sum` | `float` | Suma de xG |
| `xg_per_shot` | `float` | Promedio de xG por tiro |
| `shots_by_body_part` | `dict[str, int]` | Desglose cabeza/pie/etc. |
| `scope` | `str` | `"team"`, `"tournament"`, `"match"` o `"player-*"` |
| `jugador_id` | `str \| None` | ID Opta si se filtró por jugador |
| `jugador_name` | `str \| None` | Nombre display si se filtró por jugador |

---

## xG: fallback vs modelo

**Sin `xg_model`** — `FallbackXGStrategy`:

- Features: distancia al arco y ángulo.
- Rápido, no requiere entrenamiento.

**Con `xg_model`** — `ModelXGStrategy`:

```python
model, metrics = lpf.analytics.fit_xg_model(random_state=42)
fig, stats = lpf.analytics.plot_shots(
    equipo="boca-juniors",
    partido="1cozui22l093mgdx7d0il5bf8",
    xg_model=model,
)
```

---

## Ejemplos

### Todos los torneos de un equipo

```python
fig, stats = lpf.analytics.plot_shots(equipo="boca-juniors")
assert stats["scope"] == "team"
```

### Un torneo

```python
fig, stats = lpf.analytics.plot_shots(
    equipo="boca-juniors",
    torneo="liga-profesional-argentina-2026",
)
assert stats["scope"] == "tournament"
```

### Un partido

```python
fig, stats = lpf.analytics.plot_shots(
    equipo="boca-juniors",
    torneo="liga-profesional-argentina-2026",
    partido="1cozui22l093mgdx7d0il5bf8",
)
assert stats["scope"] == "match"
```

### Un partido, comparando ambos equipos

```python
fig, stats = lpf.analytics.plot_shots(
    equipo="rosario-central",
    torneo="liga-profesional-argentina-2025",
    partido="7h9ri34jbltnp7r699g315p0",
    incluir_rival=True,
)
# stats sigue describiendo solo a rosario-central;
# el conteo del rival aparece en la leyenda de la figura.
```

### Guardar imagen

```python
fig.savefig("shots_boca_2026.png", dpi=150, bbox_inches="tight")
```

---

## Errores

| Excepción | Causa |
|-----------|-------|
| `FileNotFoundError` | Raíz inexistente, sin eventos, o equipo/torneo/partido no encontrado |
| `ValueError` | Equipo desconocido o partido no resuelve para ese equipo |

---

## Notas de adaptación Opta

- Opta no provee `statsbomb_xg` ni coordenadas de fin de tiro; el resultado se infiere del tipo de evento de intento.
- Coordenadas Opta 0–100 se normalizan a espacio StatsBomb 120×80 en la capa de traducción.
  El eje `y` además se **invierte** (`y_sb = (100 - y_opta) * 0.8`) porque Opta tiene el
  origen abajo-izquierda y StatsBomb arriba-izquierda. Sin esa inversión la cancha queda
  espejada en vertical y los remates de la banda izquierda aparecen en la derecha.
- El `xG` de fallback usa coeficientes calibrados sobre la temporada 2025 de la Liga Profesional (24k remates, 8.4% de conversión), con distancia, ángulo del arco, cabeza y contraataque como features.
- Referencia Soccermatics: `1_plotting_shots/plot_PlottingShots.py`.
