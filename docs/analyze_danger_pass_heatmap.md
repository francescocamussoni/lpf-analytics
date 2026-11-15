# Heatmap de pases de peligro (`plot_danger_pass_heatmap`)

Capacidad **aparte** del heatmap de pases generales. Misma cancha, misma grilla
y los mismos dos alcances (cruce o torneo). No escribe archivos.

Un **pase de peligro** es un pase **completado** de **juego abierto** del club,
en la **misma posesión** que un tiro de ese club, **0–15 s** antes del **tiro
siguiente**. La posesión se reconstruye con `seq` / `period` / `team_id` y se
corta si hay un pase o tiro del rival en el medio. Cada pase cuenta **una** vez.
Los fallidos no entran.

```python
result = lpf.analytics.plot_danger_pass_heatmap(
    equipo: str,
    *,
    anio: int,
    torneo: str,
    rival: str | None = None,
    fecha: str | None = None,
    bins_x: int = 6,
    bins_y: int = 5,
    jugadores: bool = False,
)
```

CLI: `lpf analyze danger-pass-heatmap` (mismos flags que `pass-heatmap`).
`kind`: `"danger_passes"`. El encabezado dice **Pases de peligro**.

Pedir esta operación MUST NOT devolver el heatmap general, ni al revés.
`total_passes` de peligro es ≤ el del heatmap general en el mismo alcance.
El barplot de jugadores a la derecha es opcional (`jugadores=True`) y usa **solo**
esos pases de peligro.
