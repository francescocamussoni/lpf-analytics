# Amenaza esperada por posición

> Producto hermano: [amenaza esperada basada en acciones](./action_expected_threat.md).

El valor de una zona es la chance de que, desde esa celda, la pelota acabe en gol. No es la solución de una cadena de Markov. Se estima contando cómo se mueve y cómo se remata en juego abierto, y actualizando ese conteo cinco veces desde cero. La probabilidad de convertir un remate es el xG medio del modelo empaquetado.

La grilla es de 16 por 12 sobre el marco de ataque 0–105 por 0–68 metros. El índice es \(k = i_x \cdot 12 + i_y\). \(i_x = 0\) es el arco propio y \(i_x = 15\) el arco rival. El borde 105 y el borde 68 caen en la última franja. Una coordenada fuera de ese rectángulo no entra y no se recorta.

El ajuste usa todos los partidos `complete` guardados, cada `match_id` una vez. No se rehace por club ni por torneo. El rating sí es de un torneo.

## Conteos

Entran solo campos canónicos (`type_name`, `outcome`, `from_set_piece`, `shot_situation`, `own_goal`, `located`).

- Un pase entra en \(M\) y en la fila de transición si `type_name` es `pass`, no es pelota parada, y el origen y el destino están en la cancha. El pase fallido con destino adentro cuenta igual. El regate (`take_on`) no entra.
- Un traslado entra en \(M\) y en la misma fila, aparte de `n_passes`. Es el tramo que va del destino de un pase exitoso de juego abierto, con ese destino en la cancha, al origen de la próxima acción con pelota del mismo equipo en el mismo período. El jugador es el de esa acción siguiente. Si esa acción es del mismo que pasó, no hay traslado. Un toque rival con pelota, una pelota parada o el fin del período cortan el tramo. Si no cambia de zona, cuenta en la diagonal y no acredita.
- Un remate entra en \(S\) si `type_name` es `shot` y `shot_situation` es `open_play` o `fast_break`. `n_goals` cuenta los goles reales de esos remates, sin autogoles. La probabilidad de la zona no usa ese conteo.
- Penal, tiro libre directo, córner, saque de banda y el pase o el remate de pelota parada no entran. El contragolpe sí. El centro de juego abierto sí, porque es un pase. Un pase de pelota parada no inicia un traslado.

## Probabilidades

Para cada zona \(i\), si \(M_i + S_i > 0\),

\[
P(\text{mover})_i = \frac{M_i}{M_i + S_i} = 1 - P(\text{remate})_i, \qquad
P(\text{remate})_i = \frac{S_i}{M_i + S_i}.
\]

Si \(M_i + S_i = 0\), las dos valen 0.

\[
P(\text{gol}\mid\text{remate})_i = \frac{\sum \mathrm{xG}}{S_i}
\]

cuando \(S_i > 0\), y 0 si no hay remates. La suma es el xG del modelo empaquetado `xg_model.joblib` sobre los mismos remates que entran en \(S\). Antes de puntuar, cada partido se anota con la acción previa y el equipo local. Si ese archivo no se puede leer, el ajuste falla con la ruta. No se reentrena y no se usa el respaldo logístico. Un gol de mitad de cancha no pone la zona en 1. El JSON es la versión 3; una versión 2 se rechaza.

\[
T_{ij} = \frac{\text{movimientos de } i \text{ a } j}{M_i}
\]

cuando \(M_i > 0\). Si \(M_i = 0\), la fila \(i\) es de ceros. Cada zona usa su propia fila.

## Cinco actualizaciones

Con \(xT^{(0)} = 0\),

\[
xT^{(n+1)}_i = P(\text{remate})_i \, P(\text{gol}\mid\text{remate})_i + P(\text{mover})_i \sum_j T_{ij}\, xT^{(n)}_j
\]

para \(n = 0,1,2,3,4\). La primera actualización es solo probabilidad de remate por probabilidad de convertir. El valor publicado es \(xT^{(5)}\). Una zona sin acciones permanece en 0.

## Rating de un torneo

El ajuste no cambia con el crédito. Cambia la suma del jugador. `credit="added"` es el default. `credit="net"` es la otra forma. Otro valor es un error. `xt-rating` y `xt-bars` reciben `--credit added|net`.

`--equipo` limita el rating a un club. Minutos, posesión y xT salen solo de los partidos `complete` del torneo en los que el jugador alineó en ese club. El umbral de 400 minutos se aplica a esos minutos. Quien jugó en dos clubes tiene un rating distinto en cada uno. Sin `--equipo`, la tabla sigue siendo la del torneo entero. `partido`, `rival` y `fecha` no entran.

Con `added`, un pase exitoso de juego abierto o un traslado, con los dos extremos en la cancha, suma \(xT_j - xT_i\) solo cuando esa diferencia es estrictamente positiva. Todo lo demás suma 0.

Con `net`, esos mismos pases y traslados suman la diferencia aunque sea negativa. Un pase fallido de juego abierto, con el origen en la cancha, resta \(xT\) del origen. El destino no tiene que estar en la cancha: la pelota se perdió desde ahí.

Un remate no acredita. El regate no acredita.

Entran quienes tienen minutos estrictamente mayores que 400 y posesión mayor que cero en los partidos `complete` de ese torneo. El rating es

\[
\frac{\text{amenaza sumada}}{\text{posesión}} \times \frac{90}{\text{minutos}},
\qquad
\text{posesión} = \frac{\sum_m p_m \cdot \text{minutos}_m}{\sum_m \text{minutos}_m}.
\]

\(p_m\) es la fracción de acciones con pelota del equipo del jugador en el partido entero. El conjunto de tipos es el de `ON_BALL`. Los minutos salen de la alineación. Un partido sin acciones con pelota no entra en el promedio; sus minutos sí cuentan para el umbral y para el por 90. Quien supera el umbral y no suma amenaza publica 0. Quien no supera el umbral, o tiene posesión 0, no está en la lista; pedirlo por nombre es un error. Los valores publicados van a tres decimales, half-up.

## Retiro y adaptaciones

| Pieza | Decisión |
|-------|----------|
| Cadena \(xT = A\, xT + g\), con pérdidas en el denominador | Retirada. No es una definición alternativa |
| Gol de la zona como goles reales sobre remates | Retirado. La probabilidad es el xG medio del modelo empaquetado. `n_goals` sigue siendo goles reales |
| Tiro valorado como goles esperados menos el valor de la zona | Retirado. El tiro no acredita al jugador |
| Contribución dividida por partidos jugados | Retirada. El rating es por 90 minutos, ajustado por posesión, con más de 400 minutos |
| Figura de flechas y ranking de equipo o de partido | Retirados. El rating de jugadores sí acepta un club |
| Regate (`take_on`) como cambio de zona | No entra. El traslado inferido sí entra en la grilla y en el crédito |
| Pase fallido valorado en negativo | Solo con `credit="net"`, que resta el origen. Con `added` cuenta en el ajuste y no acredita |
| Cancha 105 por 68 | Sí. Grilla de 16×12 sobre ese marco en metros |
| Minutos y posesión leídos de un archivo externo | No. Minutos de la alineación. Posesión del equipo en cada partido, ponderada por los minutos del jugador |
| Zona vacía desalineada respecto de las demás | No. Cada zona usa su fila. Sin acciones, el valor es 0 |
| Penal, tiro libre, córner, saque de banda y pelota parada | No entran. Solo juego abierto. El contragolpe sí |
| Superficie distinta por torneo | No. Una superficie de toda la liga. El rating sí es de un torneo |
