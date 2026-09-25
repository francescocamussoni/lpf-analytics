# Plus-minus ajustado (método)

Esta nota define el rating que publica `fit_plus_minus` / `analyze_plus_minus_player` / `analyze_plus_minus_ranking`.

**Referencia (idéntica salvo la tabla final):** Gelade, G.A. y Hvattum, L.M. (2020), *On the relationship between +/– ratings and event-level performance statistics*, Journal of Sports Analytics 6:85–97. El plus-minus que ellos analizan es el de Pantuso, G. y Hvattum, L.M. (2019), arXiv:1911.04689.

**Corpus de producto:** eventos Opta F24 de Liga Profesional Argentina, ya normalizados. No hay tracking, no hay fecha de nacimiento en el plantel, hay una liga y dos temporadas.

Cada paso dice si es **idéntico al paper**, **igual en forma / distinto en dato**, o **omitido porque el dataset no lo permite**.

Las fórmulas usan `$...$` (inline) y `$$...$$` (bloque), el delimitador que renderiza el preview de Markdown de Cursor / VS Code y GitHub.

---

## Paso 1 — Partir el partido en segmentos

**Paper (idéntico).** Un partido $m$ se corta cada vez que cambia quién está en la cancha (sustitución o expulsión). El intervalo $s \in S_m$ se llama *segmento*. Su duración es $d(m,s)$.

**Producto.** El corte se reconstruye del feed: once inicial (`team_setup`) + `player_on` / `player_off`. Una expulsión aparece como un `player_off` sin reemplazo: el segmento siguiente tiene 10 vs 11. No se lee el color de tarjeta.

$$
S_m = \text{intervalos de lineup constante en } m
$$

---

## Paso 2 — Variable observada: gol-diferencia del local

**Paper (idéntico).**

$$
g(m,s) = \text{goles del local en } s - \text{goles del visitante en } s
$$

También se guardan $g_0(m,s)$ y $g_1(m,s)$: diferencia del local al **inicio** y al **final** del segmento (sirven para el peso de marcador).

**Producto.** Un gol es un evento `shot` con `outcome="goal"`. Un autogol mueve el marcador del equipo que lo recibe (`own_goal`), no “crédito” on-ball. Partidos sin goles entran con $g=0$.

---

## Paso 3 — Quién está en cancha

**Paper (idéntico).** $P_{m,s,h}$ y $P_{m,s,a}$ son los jugadores del local y del visitante en el segmento.

**Producto.** Mismos conjuntos, ids Opta. Local/visitante salen de `home_team` / `away_team` del documento de partido.

---

## Paso 4 — Contribución de un jugador (aquí empieza el recorte)

**Paper.** Cada jugador aporta

$$
f_{\mathrm{PLAYER}}(m,s,p)
=
\beta_p
+
\sum_{y \in Y} u(y,t,p)\,\beta^{\mathrm{AGE}}_y
+
\frac{1}{\lvert C_p\rvert}\sum_{c \in C_p}\beta^{\mathrm{COMP}}_c
$$

Edad (spline) + ajuste por las ligas en las que jugó.

**Producto — omitido por el dataset.** El plantel LPF no trae fecha de nacimiento. Hay **una** competencia. Queda solo el coeficiente base:

$$
f_{\mathrm{PLAYER}}(p) = \beta_p
$$

Una identidad (un `player_id`) tiene **un** $\beta_p$ en todo el alcance del ajuste (todos los clubes y fechas de ese modelo), como el paper cuando mira una carrera dentro de su corpus.

---

## Paso 5 — Predictor del segmento

**Paper (forma idéntica; $f_{\mathrm{PLAYER}}$ recortado).**

$$
f_{\mathrm{LHS}}(m,s)
=
\frac{11}{\lvert P_{m,s,h}\rvert}
\sum_{p \in P_{m,s,h}} f_{\mathrm{PLAYER}}(p)
-
\frac{11}{\lvert P_{m,s,a}\rvert}
\sum_{p \in P_{m,s,a}} f_{\mathrm{PLAYER}}(p)
+
f_{\mathrm{SEGMENT}}(m,s)
+
f_{\mathrm{MATCH}}(m)
$$

El factor $11/\lvert P\rvert$ hace que un 10 vs 11 no diluya a los que quedan.

**Localía (idéntica en espíritu):**

$$
f_{\mathrm{MATCH}}(m) = \beta^{H}
$$

si el partido tiene local (el caso de esta liga). El paper estima un $\beta^{H}_c$ **por competición**; aquí hay una sola $\beta^{H}$ (o una por torneo si el ajuste está recortado a un `torneo`).

**Rojas extra — omitidas.** El paper suma dummies $\beta^{\mathrm{HOMERED}}_n$ / $\beta^{\mathrm{AWAYRED}}_n$. El 10 vs 11 **ya** entra por $\lvert P\rvert$. El evento canónico no expone color de tarjeta; no se inventa.

$$
f_{\mathrm{SEGMENT}}(m,s) = 0
\quad \text{(producto)}
$$

---

## Paso 6 — Pesos del segmento

**Paper.**

$$
w(m,s) = w_{\mathrm{TIME}}(m,s)\, w_{\mathrm{DURATION}}(m,s)\, w_{\mathrm{GOALS}}(m,s)
$$

$$
w_{\mathrm{TIME}}(m,s) = \exp\bigl(\rho_1 (T - t_{\mathrm{MATCH}}(m))\bigr)
$$

$$
w_{\mathrm{DURATION}}(m,s) = \bigl(d(m,s) + \rho_2\bigr)^{\rho_3}
$$

$$
w_{\mathrm{GOALS}}(m,s) =
\begin{cases}
\rho_4 & \text{si }\lvert g_0(m,s)\rvert \ge 2 \text{ y }\lvert g_1(m,s)\rvert \ge 2 \\
1 & \text{si no}
\end{cases}
$$

$\rho_1,\rho_2,\rho_3,\rho_4$ se toman de Pantuso y Hvattum (2019). Gelade–Hvattum 2020 no reimprime el triple; **este producto usa el fallback documentado** $\rho_2=1$, $\rho_3=1$, $\rho_4=0.5$ (constantes `RHO_2`, `RHO_3`, `RHO_4` en `lpf.analytics.analysis.plus_minus`: duración en minutos con offset de un minuto; basura de marcador a la mitad). No se busca $\rho$ ni se copia $\lambda$ europeo.

**Producto.**

- $w_{\mathrm{DURATION}}$ y $w_{\mathrm{GOALS}}$: **idénticos en forma** (misma fórmula; $\rho_2=1$, $\rho_3=1$, $\rho_4=0.5$).
- $w_{\mathrm{TIME}}$: **omitido**. Dos temporadas y 2026 incompleta: descontar por antigüedad no está identificado. Historia corta ≠ Big Five 2009–2017.

$$
w(m,s) = w_{\mathrm{DURATION}}(m,s)\, w_{\mathrm{GOALS}}(m,s)
$$

---

## Paso 7 — Función objetivo (ridge)

**Paper.** Minimiza el error al cuadrado ponderado más penalizaciones $f_{\mathrm{REG}}$. Para $\beta_p$ la penalización **no** es ridge clásico: encoge hacia jugadores *similares* (compañeros con más minutos juntos) y suaviza la curva de edad.

**Producto — ridge clásico.** Sin edad y sin un prior de similares estable (poca historia), $f_{\mathrm{REG}}(\beta_p)=\lambda\beta_p$ y $f_{\mathrm{REG}}(\beta^{H})=\lambda\beta^{H}$:

$$
\min_{\beta}
\sum_{m}\sum_{s \in S_m}
w(m,s)\,
\bigl( f_{\mathrm{LHS}}(m,s) - g(m,s) \bigr)^{2}
+
\lambda
\left(
(\beta^{H})^{2}
+
\sum_{p} \beta_p^{2}
\right)
$$

Eso es el mismo mínimo que un ridge con `fit_intercept=False` sobre la matriz de diseño del paso 5 y `sample_weight` $= w(m,s)$.

**Elección de $\lambda$ (distinto del paper, no es limitación de datos).** Pantuso fija $\lambda$. Aquí $\lambda$ se busca con **optimización bayesiana 1-D** sobre $\log_{10}\lambda$, semilla `random_state`, validando con un corte **temporal** (partidos viejos vs posteriores). No se copia el $\lambda$ europeo.

---

## Paso 8 — Rating publicado

**Paper (idéntico en significado).** El rating de $p$ en el tiempo $T$ es $f_{\mathrm{AUX}}(p,T,1)$. Sin edad ni liga, eso colapsa a $\beta_p$.

$$
\text{rating}(p) = \beta_p
$$

Interpretación: cambio esperado en el gol-diferencia del equipo de $p$ por tenerlo en cancha, ya descontados compañeros, rivales y localía, encogido si jugó poco.

No es un conteo de pases ni un xG.

---

## Paso 9 — Quién se publica en un ranking

**Paper.** Listas top-20 sobre todo el corpus; para el enhanced imponen 540 minutos.

**Producto.** Umbral **540 minutos** (seis partidos completos) para *publicable*. La consulta individual igual devuelve $\beta_p$ con `publicable=false` si no llega. El ranking **omite** a los no publicables y cubre **todo** el modelo (sin filtro de club), como las tablas 14–15 del paper.

Minutos: alineación + altas/bajas del feed (no hay planilla externa; el paper tampoco la usa — usa presencia en segmentos).

---

## Qué no se implementa (el paper sí lo discute)

Estas piezas son las secciones 3–5 de Gelade–Hvattum, no el PM de Pantuso. El dataset **sí** tendría KPIs para la sección 3; se dejan fuera por alcance de producto (N chico, el enhanced sesga a ofensivos, el lift predictivo del paper ya es minúsculo).

| Pieza | Motivo |
|-------|--------|
| OLS $\mathrm{PM} \sim$ KPIs por posición | Otro spec |
| Logit ordinal de 1/X/2 | Otro spec; 2026 incompleta |
| Rating “estadístico” o enhanced (saves + key passes) | Sesga GK/DF; no es el PM |
| Bootstrap de intervalos | Costo; no es el punto estimado |
| Tracking / off-ball | Ni el paper ni Opta F24 lo tienen |

---

## Tabla resumen: paper vs producto

| Elemento | ¿Igual? | Nota |
|----------|---------|------|
| Segmentos por cambio de lineup | Sí | setup + on/off |
| $g(m,s)$ gol-diferencia local | Sí | Incluye autogoles como marcador |
| Normalización $11/\lvert P\rvert$ | Sí | Cubre 10 vs 11 |
| $\beta_p$ un jugador = una identidad | Sí | Todos los clubes del ajuste |
| $w_{\mathrm{DURATION}}$, $w_{\mathrm{GOALS}}$ | Sí | Forma del paper |
| $\beta^{H}$ localía | Sí | Una liga ⇒ un coeficiente |
| $w_{\mathrm{TIME}}$ | No | Historia corta |
| $\beta^{\mathrm{AGE}}$ | No | Plantel sin DOB |
| $\beta^{\mathrm{COMP}}$ | No | Una competencia |
| Shrinkage a similares | No | Encoge a 0 |
| Dummies extra de rojas | No | Ya está $\lvert P\rvert$; canónico sin color |
| $\lambda$ fijo Pantuso | No | Búsqueda bayesiana + corte temporal |
| Umbral 540 min / ranking global | Sí | |
| KPIs, predicción, enhanced | Fuera | Alcance, no dato |

---

## Cómo usarlo

Ver [fit_plus_minus.md](fit_plus_minus.md), [analyze_plus_minus_player.md](analyze_plus_minus_player.md), [analyze_plus_minus_ranking.md](analyze_plus_minus_ranking.md) y el [quickstart](../specs/009-plus-minus-ratings/quickstart.md) de la feature.
