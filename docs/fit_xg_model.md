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

`sklearn.linear_model.LogisticRegression` ajustado. Pasarlo a `analyze_shots`:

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
| `distance` | Distancia al arco (yardas) |
| `angle` | Ángulo al arco (radianes) |
| `body_part_head` | 1 si cabeza, 0 si pie |
| `fast_break` | 1 si contraataque (qualifier Opta 15) |

**Target**: `1` si el tiro terminó en gol (`type_id` 16 / outcome goal), `0` si no.

---

## Proceso de entrenamiento

1. Carga **todos** los archivos bajo `{data_root}/events/`.
2. Traduce a `CanonicalEvent` y filtra eventos `type_name == "shot"`.
3. Split **80/20** estratificado por partido (`GroupShuffleSplit`).
4. Ajusta `LogisticRegression` con `random_state` dado.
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
- Sin modelo, `analyze_shots` usa `FallbackXGStrategy` (heurística distancia+ángulo).
- Referencia Soccermatics: `2_fitting_xg_model/plot_xGModelFit.ipynb`.
