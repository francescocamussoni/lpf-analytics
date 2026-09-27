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
| `random_state` | `42` | Se acepta y no cambia $\lambda$ |

Retorno: `(PlusMinusModel, PlusMinusFitMetricsDict)`. `model.ratings` es $f_{\mathrm{AUX}}$ (goles por 90, con edad). Pasar `model` a las consultas.

$\lambda = 16$ fijo (Pantuso §4.4). `lambda_search="paper_default"`. `val_quadratic_loss` y `paper_lambda_loss` quedan en null.

Errores: `FileNotFoundError` (data root / torneo), `RuntimeError` (sin segmentos). No acepta `equipo`.
