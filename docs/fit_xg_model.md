# `fit_xg_model`

Entrena un modelo de **expected goals (xG)** con regresión logística sobre **todo el dataset** de eventos disponible.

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

`sklearn.pipeline.Pipeline` (one-hot de las categóricas y `LogisticRegression`). Pasarlo a `analyze_shots`:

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
| `feature_importances` | `dict[str, float]` | Coeficientes del modelo por feature |
| `n_shots_train` | `int` | Tiros en entrenamiento |
| `n_shots_test` | `int` | Tiros en test |

---

## Features del modelo

| Feature | Descripción |
|---------|-------------|
| `distance_m` | Distancia euclídea al centro del arco, en metros (120×80 yardas reescaladas a 105×68) |
| `angle_deg` | Orientación hacia el centro del arco: 0° de frente, 90° a la altura de la línea de gol |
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
- La API **no** escribe el modelo. La CLI sí: `lpf analyze xg-fit --output xg_model.joblib`.
- Desde Python, guardalo a mano si hace falta reutilizarlo:

```python
import joblib
joblib.dump(model, "xg_model.joblib")
model = joblib.load("xg_model.joblib")
```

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
- Sin modelo, `analyze_shots` usa `FallbackXGStrategy` (heurística distancia+ángulo). Eso no es este pipeline.
- La carga anota el partido completo antes de filtrar por equipo, así la acción anterior puede ser del rival.
