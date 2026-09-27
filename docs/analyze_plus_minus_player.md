# `analyze_plus_minus_player`

Valoración de **un** jugador a partir de un modelo ya ajustado. No re-entrena.

```python
from lpf.analytics import analyze_plus_minus_player

row = analyze_plus_minus_player("F. Ibarra", model=model)
# row["rating"], row["minutes"], row["publicable"], row["scope"]
```

`jugador`: Opta id o `matchName` / apellido. Ausente o ambiguo → `ValueError`. Menos de 540 min → hay rating y `publicable=False`. El `rating` es $f_{\mathrm{AUX}}$ (goles por 90, con la edad en el último partido del ajuste). Modelo incorrecto → `TypeError`. No acepta `equipo`.
