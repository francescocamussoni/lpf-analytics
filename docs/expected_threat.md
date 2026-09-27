# Amenaza esperada

La amenaza esperada de una zona es la probabilidad de que la posesión, si sigue como las posesiones históricas de la liga, termine en gol. No es la probabilidad de que el próximo pase sea gol.

La grilla es la de Karun Singh: 16 columnas de 7.5 yardas sobre 0–120 y 12 filas de \(80/12\) sobre 0–80, en el marco de ataque de quien tiene la pelota. No son las siete zonas de Sarah Rudd. El ajuste usa todos los partidos `complete` del corpus, cada partido una vez, y no se rehace por club ni por fecha.

## Definición

Para cada zona \(i\):

\[
N_i = \sum_j M_{ij} + S_i + L_i
\]

\[
A_{ij} = \frac{M_{ij}}{N_i} \quad (N_i > 0),\qquad g_i = \frac{X_i}{N_i}
\]

\[
xT = A\, xT + g \qquad \Leftrightarrow \qquad (I - A)\, xT = g
\]

\(M_{ij}\) cuenta pases completados de juego abierto de \(i\) a \(j\). \(S_i\) cuenta tiros de juego abierto o contragolpe desde \(i\). \(X_i\) es la suma del xG de esos tiros, cada uno en su punto. \(L_i\) cuenta pérdidas desde \(i\). Si \(N_i = 0\), la fila de \(A\) es 0, \(g_i = 0\) y \(xT_i = 0\).

\(g_i\) no es el xG del centro de la celda ni un promedio sobre una grilla más fina. Un gol suma el xG de ese tiro, no 1. Un tiro errado suma el xG de ese tiro, no 0.

Una zona cuyas acciones son solo pases (sin tiros ni pérdidas) se fija en \(xT_i = 0\) antes de resolver, para que una clase cerrada sin remate no vuelva singular al sistema.

## Fuente de xG

1. El estimador pasado en el pedido, si viene.
2. Si no, `xg_model.joblib` dentro de `lpf.analytics.models`.
3. Si ese archivo no está, el respaldo logístico de distancia, ángulo, cabeza y contragolpe.

Si el archivo está y no se puede leer, el ajuste falla. No se cambia de fuente en silencio. El resumen declara `passed`, `saved` o `fallback`. La cadena no reentrena el xG.

## Qué evento entra

Solo campos canónicos (`type_name`, `outcome`, `located`, `from_set_piece`, `shot_situation`, `own_goal`).

| Cuenta | Entra | No entra |
| --- | --- | --- |
| \(M\) | Pase completado (`success` o sin outcome), ubicado, con destino, que no sale de pelota parada | Pase sin destino, pase de pelota parada, toma de balón exitosa, despeje |
| \(S\), \(X\) | Tiro de juego abierto o contragolpe, ubicado, que no es en contra | Penal, tiro libre directo, córner, pelota parada, gol en contra, ocasión perdida |
| \(L\) | Pase fallido que no es pelota parada; pase en offside; toma de balón fallida; fuera; pérdida; desposeído; error; pelota protegida fuera; offside | Tackle (exitoso o fallido), intercepción, falta, pase bloqueado, saque mal ejecutado, acciones de arquero |

## Contribución

Un pase de \(i\) a \(j\) vale \(xT_j - xT_i\). Un tiro desde \(i\) vale el xG de ese tiro menos \(xT_i\). Solo entran acciones que contaron en \(M\) o en \(S\).

En un partido el número es la suma. En un torneo es la suma dividida por los partidos en los que el jugador estuvo en el campo, no por todos los partidos del torneo y no por minutos. Quien estuvo y no sumó acciones valoradas vale 0. Quien no estuvo es un error.

Los valores que se leen (celdas, consulta, ranking, pie, barras) van a tres decimales con redondeo half-up. El \(xT\) guardado y el total que ordena el ranking no se redondean. Dos filas que se leen igual conservan el orden del total sin redondear.

## Qué queda afuera

- Las siete zonas de Rudd y los estados de pelota parada.
- Zonas con y sin presión.
- Conducciones como transiciones.
- Despejes contados como pases.
- Valorar el tiro con el gol realizado (0 o 1) en lugar del xG.
- El xG del centro de la celda.
- Dividir por partidos que el jugador no jugó.
- Reajustar la cadena en cada partido o para cada jugador.
