# `plot_radar_player`

Figura de radar (polar + densidades) para un jugador en un torneo. No escribe archivos.
Consume [`analyze_radar_player`](analyze_radar_player.md).

```python
result = lpf.analytics.plot_radar_player(
    equipo: str,
    *,
    torneo: str,
    jugador: str,
)
plt.close(result["figure"])
```

Tema oscuro. Un polígono: relleno = primario del club, borde = secundario.
Escudo, título y subtítulo centrados en la figura; debajo el radar y las densidades.
Radio 0–máximo del grupo (métricas invertidas: el borde es el mínimo / mejor).
CLI: `lpf analyze player-radar`.
