# Plus-minus ajustado (método)

Esta nota define el rating que publica `fit_plus_minus` / `analyze_plus_minus_player` / `analyze_plus_minus_ranking`.

**Referencia:** Gelade, G.A. y Hvattum, L.M. (2020), *On the relationship between +/– ratings and event-level performance statistics*, Journal of Sports Analytics 6:85–97. El plus-minus que ellos analizan es el de Pantuso, G. y Hvattum, L.M. (2019), arXiv:1911.04689, secciones 3.2 y 4.4.

**Corpus de producto:** eventos Opta F24 de Liga Profesional Argentina, ya normalizados, más `dateOfBirth` del plantel.

Las fórmulas usan `$...$` (inline) y `$$...$$` (bloque).

---

## Paso 1 — Partir el partido en segmentos

Un partido $m$ se corta cada vez que cambia quién está en la cancha (sustitución o expulsión). El intervalo $s \in S_m$ se llama *segmento*. Su duración $d(m,s)$ está en **minutos**.

Una expulsión es un evento canónico `card` con valor `second_yellow` o `red` (qualifiers Opta 32–35, los mismos que usa el control de calidad de la ingesta). El segmento siguiente guarda cuántas expulsiones acumula cada equipo. El $11/|P|$ sigue saliendo de quién está en cancha.

---

## Paso 2 — Variable observada: gol-diferencia del local

$$
g(m,s) = \text{goles del local en } s - \text{goles del visitante en } s
$$

$g_0(m,s)$ y $g_1(m,s)$ son la diferencia del local al inicio y al final del segmento. Un autogol mueve el marcador del equipo que lo recibe.

---

## Paso 3 — Predictor del segmento

El paper escribe $\frac{90}{d} f_{\mathrm{LHS}}$ igual a la suma de ratings. Despejado, y con una sola liga:

$$
f_{\mathrm{LHS}}(m,s)
=
\frac{d(m,s)}{90}
\left(
\frac{11}{|P_{m,s,h}|}
\sum_{p \in P_{m,s,h}} f_{\mathrm{PLAYER}}(m,p)
-
\frac{11}{|P_{m,s,a}|}
\sum_{p \in P_{m,s,a}} f_{\mathrm{PLAYER}}(m,p)
+
f_{\mathrm{SEGMENT}}(m,s)
+
\beta^{H}
\right)
$$

$\beta_p$ y $\beta^{H}$ quedan en **goles por 90 minutos**. $\beta^{\mathrm{COMP}}$ no entra: el mismo sumando en los dos equipos se anula en la diferencia, también en un 10 contra 11.

$$
f_{\mathrm{PLAYER}}(m,p)
=
\beta_p
+
\sum_{y \in Y} u(y, t_{\mathrm{MATCH}}(m), p)\,\beta^{\mathrm{AGE}}_y
$$

$Y = \{16,\ldots,42\}$. $u$ interpola la edad entre dos enteros y recorta fuera del rango. Sin fecha de nacimiento, ese jugador no lleva término de edad. Las expulsiones:

$$
r(m,s,n) =
\begin{cases}
1 & \text{si el local acumula exactamente } n \text{ expulsiones y el visitante ninguna} \\
-1 & \text{si el visitante acumula exactamente } n \text{ y el local ninguna} \\
0 & \text{en otro caso, incluido 10 contra 10}
\end{cases}
$$

$$
f_{\mathrm{SEGMENT}}(m,s)
=
\begin{cases}
\sum_{n=1}^{4} r(m,s,n)\,\beta^{\mathrm{HOMERED}}_n & \text{si }\sum_n r(m,s,n) \ge 0 \\
\sum_{n=1}^{4} r(m,s,n)\,\beta^{\mathrm{AWAYRED}}_n & \text{si }\sum_n r(m,s,n) < 0
\end{cases}
$$

---

## Paso 4 — Pesos

Valores de Pantuso §4.4: $\rho_1 = 0.1$, $\rho_2 = 300$, $\rho_3 = 300$, $\rho_4 = 2.5$.

$$
w(m,s) = w_{\mathrm{TIME}}(m)\, w_{\mathrm{DURATION}}(m,s)\, w_{\mathrm{GOALS}}(m,s)
$$

$$
w_{\mathrm{DURATION}}(m,s) = \frac{d(m,s) + 300}{300}
$$

Gelade imprime este factor como potencia $(d+\rho_2)^{\rho_3}$. Con $\rho_3 = 300$ esa potencia no es usable. El preprint, que es la fuente de los números, escribe el cociente. Este producto usa el cociente.

$$
w_{\mathrm{GOALS}}(m,s) =
\begin{cases}
1/2.5 & \text{si } |g_0| \ge 2 \text{ y } |g_1| \ge 2 \\
1 & \text{si no}
\end{cases}
$$

Esos segmentos pesan **menos**. Pantuso publica $\rho_4 = 2.5$ en ese mismo caso, o sea que en el paper pesan más. Acá se usa el inverso.

$$
w_{\mathrm{TIME}}(m) = \exp\bigl(-0.1 \cdot (T - t_{\mathrm{MATCH}}(m))\bigr)
$$

con el tiempo en años y $T$ el último kickoff del ajuste. La prosa de Pantuso descuenta partidos viejos. El exponente impreso $e^{\rho_1(T-t)}$ con $\rho_1 > 0$ hace lo contrario. Se sigue la prosa.

$w_{\mathrm{TIME}}$ se aplica en el ajuste, no dentro del peso guardado en el segmento, porque depende de $T$.

---

## Paso 5 — Función objetivo

$$
\min_{\beta}
\sum_{m,s}
\bigl(w(m,s)\, f_{\mathrm{LHS}}(m,s) - w(m,s)\, g(m,s)\bigr)^{2}
+
\sum_{j}
\bigl(f_{\mathrm{REG}}(\beta_j)\bigr)^{2}
$$

El peso entra al cuadrado. Para localía y para cada dummy de roja, $f_{\mathrm{REG}}(\beta) = \lambda \beta$, así que la penalización es $(\lambda \beta)^{2}$.

La curva de edad, en los nudos interiores, penaliza la segunda diferencia. Los extremos 16 y 42 no se penalizan:

$$
f_{\mathrm{REG}}(\beta^{\mathrm{AGE}}_y)
=
\lambda
\left(
\beta^{\mathrm{AGE}}_y
-
\frac{\beta^{\mathrm{AGE}}_{y-1} + \beta^{\mathrm{AGE}}_{y+1}}{2}
\right)
\quad y \in \{17,\ldots,41\}
$$

Cada jugador se encoge hacia hasta 35 compañeros del mismo equipo (los de más minutos juntos). $w_{\mathrm{SIMILAR}} = 0.85$ y $w_{\mathrm{AGE}} = 0.35$:

$$
f_{\mathrm{REG}}(\beta_p)
=
\lambda
\left(
f_{\mathrm{AUX}}(p, T, 1)
-
\frac{w_{\mathrm{SIMILAR}}}{|P^{\mathrm{SIM}}_p|}
\sum_{p' \in P^{\mathrm{SIM}}_p}
f_{\mathrm{AUX}}(p', t_{\mathrm{SIM}}(p,p'), w_{\mathrm{AGE}})
\right)
$$

$$
f_{\mathrm{AUX}}(p, t, w)
=
\beta_p
+
w \sum_{y \in Y} u(y, t, p)\,\beta^{\mathrm{AGE}}_y
$$

Sin compañeros, el segundo término no está y el prior es cero. El programa es cuadrático y sin restricciones. Se resuelve como mínimos cuadrados aumentados (`scipy.sparse.linalg.lsqr`).

---

## Paso 6 — $\lambda$

Pantuso §4.4 publica $\lambda = 16$. El ajuste usa ese valor. La penalización de cada término es $(16\beta)^{2}$. `random_state` se acepta y no cambia $\lambda$. El resumen deja `lambda_search = "paper_default"`, y `val_quadratic_loss` y `paper_lambda_loss` en null. El artefacto sigue guardando `lambda_domain = (0.01, 10000)`; el ajuste no lo consulta.

---

## Paso 7 — Rating publicado

$$
\mathrm{rating}(p) = f_{\mathrm{AUX}}(p, T, 1) = \beta_p + \text{efecto de edad de } p \text{ en } T
$$

Interpretación: cambio esperado en el gol-diferencia **por 90 minutos** de tener a $p$ en cancha, ya descontados compañeros, rivales, localía, edad y expulsiones, encogido hacia sus compañeros si jugó poco.

El ranking y la consulta ordenan y devuelven ese número. El umbral de publicación sigue siendo **540 minutos** (Gelade, sección 3). Quien no llega igual tiene rating, con `publicable = false`.

---

## Qué no se implementa

| Pieza | Motivo |
|-------|--------|
| $\beta^{\mathrm{COMP}}$ | Una liga: el término se anula en la diferencia |
| OLS de KPIs sobre el PM (Gelade §3) | Otro alcance |
| Logit de partidos como producto (Gelade §4) | Fuera de alcance |
| Rating enhanced (saves + key passes) | Gelade §5; el lift del paper es mínimo |
| Bootstrap de intervalos | No es el punto estimado |

---

## Tabla resumen

| Elemento | Nota |
|----------|------|
| Segmentos por cambio de lineup | setup + on/off |
| $g(m,s)$ gol-diferencia local | Incluye autogoles como marcador |
| $f_{\mathrm{LHS}}$ con $d/90$ y $11/|P|$ | Goles por 90 |
| $\beta_p$ una identidad | Todos los clubes del ajuste |
| Edad 16–42 | `dateOfBirth`; sin fecha, sin término de edad |
| $w_{\mathrm{DURATION}} = (d+300)/300$ | Cociente del preprint, no la potencia de Gelade |
| $w_{\mathrm{GOALS}} = 1/2.5$ | Marcador ya definido pesa menos (inverso de Pantuso) |
| $w_{\mathrm{TIME}} = e^{-0.1 \cdot \text{años}}$ | Signo de la prosa, no del exponente impreso |
| Shrinkage a hasta 35 compañeros | $w_{\mathrm{SIMILAR}}=0.85$, $w_{\mathrm{AGE}}=0.35$ |
| $\beta^{H}$ y ocho dummies de roja | Ridge clásico, adentro de $d/90$ |
| $\beta^{\mathrm{COMP}}$ | Omitido: se anula |
| $\lambda$ | 16 fijo (Pantuso §4.4) |
| Umbral 540 min | Publicación, no entra al ajuste |
| Rating publicado | $f_{\mathrm{AUX}}(p, T, 1)$ |

---

## Cómo usarlo

Ver [fit_plus_minus.md](fit_plus_minus.md), [analyze_plus_minus_player.md](analyze_plus_minus_player.md), [analyze_plus_minus_ranking.md](analyze_plus_minus_ranking.md) y el [quickstart](../specs/009-plus-minus-ratings/quickstart.md) de la feature.
