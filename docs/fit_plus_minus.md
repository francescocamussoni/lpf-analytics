# `fit_plus_minus`

Ajusta el plus-minus regularizado. **No escribe archivos.** Método: [plus_minus.md](plus_minus.md).

```python
import lpf.analytics as A

model, metrics = A.fit_plus_minus()  # todos los complete
model, metrics = A.fit_plus_minus(torneo="liga-profesional-argentina-2026", random_state=42)
```

| Parámetro | Default | Alcance |
|-----------|---------|---------|
| `torneo` | `None` (corpus) | Slug de temporada |
| `random_state` | `42` | Semilla de la búsqueda de $\lambda$ |

Retorno: `(PlusMinusModel, PlusMinusFitMetricsDict)`. Pasar `model` a las consultas.

Con menos de 8 partidos complete, la búsqueda de $\lambda$ se salta (`lambda_search="skipped_small_sample"`, $\lambda=1$).

Errores: `FileNotFoundError` (data root / torneo), `RuntimeError` (sin segmentos). No acepta `equipo`.
