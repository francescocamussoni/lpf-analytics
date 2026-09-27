# `analyze_plus_minus_ranking`

Listado de publicables (≥ 540 min) de **todo** el modelo, ordenado por $f_{\mathrm{AUX}}$ descendente (empate: más minutos, luego id). Sin filtro de club. El número es goles por 90, con edad.

```python
from lpf.analytics import analyze_plus_minus_ranking

table = analyze_plus_minus_ranking(model=model)
```

Lista vacía si nadie supera el umbral. Un `equipo` con valor (CLI) es error de alcance. No re-entrena.

CLI (escribe CSV; la función Python no toca disco):

```text
lpf --json analyze plus-minus-ranking --model pm.json --output ranking-plus-minus.csv
```

Columnas: `rank`, `jugador_id`, `jugador`, `rating`, `minutes`. Solo publicables (≥ 540 min).
