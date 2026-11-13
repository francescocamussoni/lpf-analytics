# Amenaza esperada basada en acciones

Producto **distinto** de la [amenaza por posición](./expected_threat.md). Valora pases y traslados de juego abierto como

\[
xT = \hat{p}(\text{la cadena termina en remate}) \times \hat{xG}(\text{features}).
\]

El goles esperados **real** del remate que cierra una cadena sale del modelo empaquetado `xg_model.joblib` (etiqueta del segundo paso). No se usan goles/tiros ni se reentrena xG aquí.

## Cadenas

Solo juego abierto. Se corta por cambio de equipo, falta, remate, pase fallido o fin de período. El peligro de una cadena es la suma de amenazas de pases/traslados más el xG empaquetado del remate final si existe.

## Features

Geometría (105×68), tipo de pase **exclusivo** (centro > filtrado > pelotazo > simple; traslado aparte), parte del cuerpo, marcador del dueño (`winning` / `drawing` / `losing`) por acción, e historial corto de cadena.

## Bake-off

Validación por `match_id`. Candidatos: XGBoost tabular vs memoria de secuencia (historial + modelo lineal/logístico). Si el secuencial no mejora, gana XGBoost. Se publica importancia de features del ganador (SHAP opcional).

## Jugadores

Suman pases y traslados (completos o fallidos) y remates (xG empaquetado). Torneo: más de 400 minutos, por 90 ajustado por posesión. Partido: suma cruda.

## Figuras

Una cancha por cadena: colores del club, remate distinto, traslado punteado, grosor∝amenaza, jugadores etiquetados, ataque siempre a la derecha. Barras de rating con los mismos números que la tabla.

## Adaptación vs Soccermatics

Se conserva el producto de dos pasos; se reemplaza el xG de la lección por el modelo empaquetado del producto; se añaden tipo de pase, cuerpo y marcador; el fit cubre todos los torneos argentinos `complete` del corpus.
