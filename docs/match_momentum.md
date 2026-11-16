# Momentum de un partido

Una llamada usa un solo modelo. `source` es `position` o `action`. El gráfico es la diferencia entre el local y la visita. El local queda arriba.

## Valor de una situación

Solo juego abierto. Penal, tiro libre, córner, saque de banda y el resto de la pelota parada no entran. El regate no entra. Un autogol no entra. Un traslado de menos de 5 metros no entra. La distancia es la recta entre origen y destino. Este corte es solo del momentum.

Con `position`, un pase exitoso vale el xT de la zona de destino y un pase fallido vale el xT de la zona de origen. Un traslado de al menos 5 metros vale el xT de la zona donde termina. El tramo es el de la superficie. Un remate de `open_play` o `fast_break` vale su xG empaquetado.

Con `action`, un pase vale `threat`. Un traslado de al menos 5 metros también. Un remate vale `shot_xg`. No se suma el peligro de la cadena.

## Serie

En cada minuto, cada equipo se queda con su máximo. Si ese máximo pasa de 0.1, queda en 0.1. No hay otro corte. Un minuto sin situaciones vale 0. El momentum es local menos visita.

Cada tiempo tiene su propio eje, del primer minuto con una situación o un gol al último. El entretiempo no arrastra el máximo. La serie que devuelve `analyze_match_momentum` no está suavizada.

## Gráfico

`plot_match_momentum` dibuja un solo reloj, de 0 a 90. Cada tiempo se suaviza con un gaussiano de sigma 1, sin cruzar el entretiempo. Una línea punteada en el 45 separa los tiempos. El relleno de arriba es el color primario del local y el de abajo el de la visita, con borde blanco. Los dos escudos van a la izquierda del gráfico. El título, la fecha y la palabra Momentum quedan centrados sobre esa línea del 45.

Cada gol es una línea punteada del color de quien lo convirtió, desde el valor de ese minuto hasta un círculo, poco antes de los minutos. Un gol de pelota parada se marca aunque no haya entrado en la serie. El autogol se anota para el otro equipo. La función no escribe un archivo.

`position` lee `xt.json` y `action` lee `action_xt.json`. Los dos leen `xg.joblib`. Si falta un modelo, se pregunta si se entrena.
