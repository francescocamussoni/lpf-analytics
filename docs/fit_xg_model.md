# `fit_xg_model`

Entrena un modelo de **expected goals (xG)** con XGBoost sobre **todo el dataset** de eventos disponible.

```python
model, metrics = lpf.analytics.fit_xg_model(
    *,
    random_state: int = 42,
)
```

---

## Parámetros

| Parámetro | Default | Descripción |
|-----------|---------|-------------|
| `random_state` | `42` | Semilla para split train/test y fitting |

**No acepta** `equipo`, `torneo` ni `partido`. Cualquier keyword extra produce `TypeError`.

---

## Retorno

### `model`

`sklearn.pipeline.Pipeline` (one-hot de las categóricas y `XGBClassifier`: 200 árboles, profundidad 4, tasa 0,08, sin reponderar los goles). Pasarlo a `analyze_shots`:

```python
model, metrics = lpf.analytics.fit_xg_model(random_state=42)

stats = lpf.analytics.analyze_shots(
    equipo="boca-juniors",
    partido="1cozui22l093mgdx7d0il5bf8",
    xg_model=model,
)
```

### `XGModelMetricsDict`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `auc_roc` | `float` | AUC-ROC en hold-out (objetivo ≥ 0.70 en validación) |
| `brier_score` | `float` | Brier score en test (menor = mejor calibración) |
| `feature_importances` | `dict[str, float]` | Ganancia del booster, normalizada para que sume 1 |
| `n_shots_train` | `int` | Tiros en entrenamiento |
| `n_shots_test` | `int` | Tiros en test |

---

## Features del modelo

| Feature | Descripción |
|---------|-------------|
| `distance_m` | Distancia euclídea al centro del arco, en metros, sobre la cancha 105×68 |
| `open_deg` | Abertura del arco de 7,32 m vista desde el tiro, en grados. Más grados es un arco que se ve más grande |
| `minute` | Minuto Opta, incluida la adición |
| `is_home` | 1 si tira el local |
| `situation` | `penalty`, `direct_free_kick`, `from_corner`, `set_piece`, `fast_break`, `open_play` |
| `body_part_detail` | `head`, `left_foot`, `right_foot`, `other` |
| `last_action` | Acción on-ball anterior en el mismo período (`pass`, `cross`, `head_pass`, `through_ball`, `rebound`, y otras) |

**Target**: `1` si el tiro terminó en gol (`type_id` 16 / outcome goal), `0` si no.

Entran tiros con coordenadas de partidos con local resuelto. Quedan afuera los autogoles, los tiros sin `x`/`y` y los partidos donde no se puede identificar al local. La predicción usa las mismas columnas.

---

## Proceso de entrenamiento

1. Carga **todos** los archivos bajo `{data_root}/events/`.
2. Traduce cada partido completo, anota la acción anterior y si el tiro es local, y se queda con tiros ubicados que no son autogol.
3. Split **80/20** por partido (`GroupShuffleSplit`).
4. Ajusta el `Pipeline` con `random_state` dado.
5. Evalúa en hold-out y devuelve métricas.

---

## Rendimiento

- Primera ejecución: ~30–60 segundos con ~1.700 archivos de partido (depende del hardware).
- `fit_xg_model` no escribe el archivo. `lpf analyze xg-fit` lo guarda en `{data_root}/models/xg.joblib`.
- Sin ese archivo, `analyze_shots` pregunta si hay consola. Un sí entrena y guarda. Un no levanta `ModelMissing`.

---

## Ejemplo completo

```python
import lpf.analytics

lpf.analytics.configure()

model, metrics = lpf.analytics.fit_xg_model(random_state=42)

print(f"AUC: {metrics['auc_roc']:.3f}")
print(f"Brier: {metrics['brier_score']:.4f}")
print(f"Features: {metrics['feature_importances']}")
print(f"Train/test shots: {metrics['n_shots_train']}/{metrics['n_shots_test']}")

assert metrics["auc_roc"] >= 0.70  # gate de calidad del spec
```

---

## Errores

| Excepción | Causa |
|-----------|-------|
| `RuntimeError` | Menos de 100 tiros en todo el dataset |
| `FileNotFoundError` | Raíz inexistente o sin eventos |
| `TypeError` | Argumentos de subsetting no permitidos |

---

## Notas

- Opta no trae xG pre-calculado (a diferencia de StatsBomb `statsbomb_xg`).
- Sin `xg_model` y sin `{data_root}/models/xg.joblib`, `analyze_shots` pregunta si hay una consola. No hay fórmula de reemplazo.
- La carga anota el partido completo antes de filtrar por equipo, así la acción anterior puede ser del rival.
