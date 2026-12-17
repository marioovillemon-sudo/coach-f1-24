# Documento de decisiones - Coach F1 24

Que se eligio en cada modulo, por que, que se descarto y que se pierde. Sale de `AVANCE.md`, que tiene el detalle paso a paso. Lo marcado con (D) es del diseño inicial y viene de `coach-f1-decisiones.md`. Las metricas completas estan en `medicion.md`.

Las decisiones marcadas con **[fallo]** no estaban previstas: se tomaron al ver algo que salia mal.

## Las cinco que mas pesan

1. **Comparar cada curva con una referencia fija**, y no usar valores absolutos. Permite un solo modelo para todas las curvas (2.2 y 4.1).
2. **Etiquetar a mano con 40 curvas a ciegas**. Permite medir cuanto influye ver la propuesta automatica (3.3).
3. **Usar la red y no los umbrales**, aunque los umbrales ganan en el test (4.4).
4. **Sin umbral de puntuacion en el RAG**: no separa lo que esta fuera de tema (5.4).
5. **Comprobar con codigo lo que escribe el LLM** y pedirle una correccion (7.1 y 7.2).

## 1. Telemetria

### 1.1 Telemetria UDP del juego, solo 3 paquetes (D)
- **Elegido**: Motion, Lap Data y Car Telemetry, formato 2024, a 127.0.0.1:20777.
- **Por que**: es la fuente oficial, en tiempo real y con mis propios datos. Esos 3 paquetes traen todas las columnas necesarias.
- **Descartado**: leer el HUD de la pantalla (lento y poco fiable), usar solo FastF1 (no son datos mios) y guardar todos los paquetes en bruto (mas datos y mas complejo).
- **Se pierde**: desgaste, daños y circuito, que van en otros paquetes. El circuito se indica con la carpeta.

### 1.2 Una fila por cada paquete Car Telemetry (D)
- **Elegido**: guardar el ultimo Motion y Lap Data recibidos y escribir la fila al llegar la telemetria.
- **Por que**: es simple, y los 3 paquetes llegan casi a la vez.
- **Descartado**: juntarlos por numero de frame. Es exacto, pero hay que dejar paquetes en espera.
- **Se pierde**: puede haber un desfase de hasta 1 frame, unos 16 ms a 60 Hz.

### 1.3 Ignorar la sesion 0 [fallo]
- **Que paso**: en la primera prueba real aparecio un `sesion_0.csv` solo con la cabecera. Lo mas probable es que fueran paquetes del menu.
- **Elegido**: descartar esos paquetes antes de abrir el CSV.
- **Descartado**: crear el CSV al escribir la primera fila. Evita ficheros vacios, pero podria grabar filas del menu sin sentido.

### 1.4 Simulador que pasa por el grabador real
- **Elegido**: un simulador manda paquetes UDP con errores conocidos (seed 42) y los graba `grabador.py`.
- **Por que**: se prueba el camino completo sin el juego, y se sabe que error hay en cada curva para comprobar el detector.
- **Descartado**: escribir el CSV directamente (no prueba el grabador), errores de intensidad variable y varios errores por curva (mas dificiles de comprobar).
- **Se pierde**: realismo. Es un piloto todo o nada, sin dinamica real. **Solo sirve para probar el codigo; ningun modelo se entrena con el.**

## 2. Curvas y referencia

### 2.1 Detectar las curvas con el volante y la mediana de todas las vueltas
- **Elegido**: es curva la zona donde la mediana de |volante| pasa de 0.1. El diseño inicial hablaba de zonas de frenada y velocidad minima.
- **Por que**: una curva es donde se gira. La mediana evita que un trompo en una vuelta invente o borre una curva.
- **Descartado**: curvatura de la trayectoria (mas sensible al ruido) y G lateral (depende de la velocidad).
- **Se pierde**: en Austria salen 7 de 10 curvas. T2, T5 y T8 se hacen a fondo y con poco volante. Bajar el umbral a 0.03 saca T2, pero junta otras curvas.

### 2.2 Referencia: la mejor curva valida de todas las sesiones [fallo]
- **Que paso**: la mejor curva salia de la propia sesion, asi que la mejor vuelta de cada sesion siempre era `ok`.
- **Elegido**: calcular la referencia una sola vez, con todo grabado, y no cambiarla salvo con `--rehacer`.
- **Por que**: si cambia, las etiquetas anteriores quedan comparadas con otra cosa. Solo cuentan las curvas validas, porque salirse de pista puede dar ventaja.
- **Descartado**: actualizarla sola en cada grabacion y usar una vuelta completa, que no es la mejor en todas las curvas.
- **Se pierde**: es mi mejor paso, no el de un piloto rapido. Dice cuanto pierdo frente a mi, no cual es el limite.

### 2.3 Metros fijos por circuito [fallo]
- **Que paso**: si cada sesion detecta sus curvas, 5 m de diferencia cambian el tiempo entre 0.06 y 0.1 s, mas que el umbral de `ok` (0.05 s).
- **Elegido**: los metros y la longitud del circuito van fijos en `circuitos.py`. El detector queda para circuitos nuevos.
- **Descartado**: buscar el nombre por numero de curva. Una curva de mas o de menos desplazaria todos los nombres sin avisar.
- **Se pierde**: hay que preparar cada circuito a mano.

### 2.4 Limpieza: vale el ultimo intento
- **Elegido**: si la distancia vuelve atras, se quitan las filas del intento anterior. Se descartan las vueltas que no llegan al 95 % de la longitud.
- **Que se vio con datos reales**: dos reinicios de vuelta (5 y 21) y dos trompos en los que el coche retrocede (14 y 25). La limpieza los resuelve y el tiempo perdido en el trompo se conserva.
- **Se pierde**: no esta probado con un flashback real, porque no hay ninguno grabado.

### 2.5 Invalidar por curva y no por vuelta [fallo]
- **Que paso**: una infraccion al final de la vuelta invalidaba tambien las curvas anteriores, que estaban bien.
- **Elegido**: la curva es invalida si el juego ya tenia la marca al acabar su ventana (hasta 100 m despues).
- **Descartado**: marcar solo la curva donde salta la marca. Aprovecha mas curvas, pero se aparta de lo que dice el juego.
- **Se pierde**: las curvas posteriores a la infraccion quedan invalidas aunque esten bien. Son 68 de 175.

### 2.6 Como se mide cada curva [fallo]
Las tres reglas salieron de medidas mal tomadas:

| Medida | Fallo | Arreglo | Limite que queda |
|---|---|---|---|
| Ventana | La de la curva 2 entraba en la salida de la 1 y cogia su velocidad minima | Recortar la ventana y buscar la minima solo dentro de la curva | - |
| `punto_gas` | Se buscaba despues de la velocidad minima. En curvas rapidas la minima llega con el gas ya a fondo: T7 de la vuelta 3 daba 3093 m y era 3053 m | Buscar desde donde menos se acelera | Dos levantadas, si la segunda es mas suave |
| `punto_frenada` | Entre T9 y T10 cogia la frenada de la curva vecina | Contar solo cuando se pisa el freno dentro de la ventana y antes de acabar la curva | Si se frena sin soltar desde la curva anterior sale "sin frenada" |

- **Descartado**: coger la ultima subida a fondo (se confunde con correcciones a la salida) y ventanas mas cortas (se pierden frenadas largas como la de T3).

## 3. Etiquetado

### 3.1 Una etiqueta por curva, puesta a mano
- **Elegido**: herramienta de consola con 4 graficas (velocidad, freno, acelerador y volante) de la curva frente a la mejor. Son 175 etiquetas.
- **Por que**: el coach da consejos por curva. Con los numeros solos costaba distinguir los errores. El eje X va en metros para comparar el mismo punto de la pista.
- **Descartado**: etiquetar por vuelta, varias etiquetas por curva y guardar una imagen por curva (sin zoom y hay que abrirlas a mano).
- **Se pierde**: si hay dos errores en una curva solo queda la causa principal, segun el orden de `criterios_etiquetado.md`.

### 3.2 Ensayo con 21 curvas y empezar de cero [fallo]
- **Que paso**: en el ensayo, el umbral de 10 m para `frenar_pronto` era demasiado estricto en 6 curvas. Ademas, con la referencia nueva, 6 de los 10 `ok` perdian 0.05 s o mas.
- **Elegido**: ajustar los criterios (v2) y volver a etiquetar todo. El ensayo se guarda aparte y no se usa para entrenar.
- **Se pierde**: el umbral nuevo se ajusto con solo 21 curvas.

### 3.3 Propuesta automatica, con 40 curvas a ciegas
- **Elegido**: el etiquetador propone una etiqueta con los umbrales y yo la acepto o la cambio. Las 40 primeras, al azar (seed 42), van sin ver la propuesta.
- **Por que**: se va mas rapido en los casos claros, y las 40 a ciegas miden si la propuesta influye.
- **Resultado**: influye mucho. Coincido con ella en 18 de 40 a ciegas (45 %) y en 119 de 135 viendola (88 %).
- **Descartado**: todo a ciegas (mas limpio, pero mas lento) y usar directamente los umbrales (no serian etiquetas hechas a mano).
- **Se pierde**: 135 etiquetas se parecen mas a los umbrales que a mi criterio. Es la limitacion principal de los datos.

### 3.4 No repetir las 41 curvas con propuesta `otro`
- **Elegido**: usar las 175 etiquetas tal cual y medir el sesgo entrenando con y sin esas curvas.
- **Descartado**: que las repitiera otro modelo. Se estaria evaluando el clasificador con etiquetas de otro modelo.
- **Resultado**: quitarlas empeora, dentro de lo que pasa al quitar 40 al azar. No se ve que estropeen el modelo, pero tampoco demuestra que no haya sesgo.

### 3.5 Guardar las etiquetas por vuelta y nombre
- **Elegido**: emparejar por vuelta + nombre (T3) y no por numero de curva.
- **Por que**: si cambia la deteccion, las curvas se renumeran y las etiquetas acabarian en otra curva.
- **Descartado**: emparejar por metros. No depende de los nombres, pero es mas dificil de leer y hay que elegir una tolerancia.
- **Se pierde**: si se cambia un nombre en `circuitos.py`, hay que cambiarlo tambien en las etiquetas.

## 4. Modelos de ML

### 4.1 Variables: diferencias con la referencia
- **Elegido**: diferencia de frenada, entrada, minima, punto de la minima y gas, mas `frena` (1/0).
- **Por que**: T3 se hace a 70 km/h y T9 a 220. Con diferencias caben en un solo modelo.
- **Descartado**: un modelo por curva. Solo habria 25 casos por curva.
- **Se pierde**: hay errores que estas variables no explican, como un trompo. En T4 de la vuelta 14 la regresion estima 0.47 s y se perdieron 7.70 s.

### 4.2 Cinco clases
- **Elegido**: unir `entrar_pasado` a `frenar_tarde` solo en el modelo y mantener `otro`.
- **Por que**: solo hay 4 `entrar_pasado`, y en las 4 se frena igual o mas tarde y se entra mas rapido. `otro` permite decir "pierdes tiempo, pero no se por que".
- **Se pierde**: el coach no distingue entrar pasado. `otro` mezcla cosas distintas: levantar en vez de frenar, trompos y frenar de mas.

### 4.3 Reparto 70/30 y eleccion por validacion cruzada
- **Elegido**: reparto aleatorio estratificado (`random_state=42`), 121 curvas de train y 52 de test. Los modelos se eligen con validacion cruzada en train; el test no decide nada.
- **Por que**: es lo visto en clase, y asi el test no influye en la eleccion.
- **Descartado**: usar las 40 a ciegas como test. Son etiquetas mas fiables, pero menos casos. Se analizan aparte.
- **Se pierde**: curvas de la misma vuelta caen en train y en test. Cada curva de test vale casi 2 puntos.

### 4.4 Clasificador: red con el tiempo perdido
- **Elegido**: la red, por tener el mejor F1 macro en validacion cruzada (0.667). En test: accuracy 0.750 y F1 macro 0.714.
- **Los umbrales ganan en el test (F1 macro 0.809)**. Es lo esperable: 135 de las 175 etiquetas se pusieron viendo su propuesta.
- **Por que no se usan los umbrales**: en las 40 curvas a ciegas, donde la etiqueta es solo mi criterio, la red acierta el 75 % y los umbrales el 47.5 %. Ojo: son 40 curvas, cada una vale 2.5 puntos.
- **Por que F1 macro y no accuracy**: decir siempre `ok` acierta el 31 % sin saber nada. El F1 macro cuenta igual todas las clases y baja a 0.09.
- **Descartado**: Random Forest y boosting, probablemente algo mejores pero mas dificiles de explicar.
- **Se pierde**: una red no se lee como un arbol, y hay algo de sobreajuste (0.826 en train). `gas_tarde` y `frenar_tarde` tienen pocos casos; en logistica y arbol se compensa con `class_weight='balanced'`, pero la red de sklearn no lo admite.

### 4.5 Regresion: lineal
- **Elegido**: la lineal, la mejor en validacion cruzada (MSE 0.082). En test: MSE 0.095 y R2 0.34.
- **La polinomica gana en el test (R2 0.44)**, pero es la peor en validacion cruzada (0.555) y llega a R2 0.91 en train: es inestable y sobreajusta.
- **Que aporta**: los pesos se leen. Perder 10 km/h de minima va con unos 0.15 s. Son asociaciones, no causas, porque las variables estan relacionadas entre si.
- **Sin los 2 trompos**: pierden 6-8 s y dominarian el MSE.
- **Se pierde**: el R2 es bajo. Falla sobre todo en las curvas que pierden mas de 1 s. Orienta, no da decimas.

## 5. RAG

### 5.1 Cortar por secciones, con un maximo de 800 caracteres
- **Elegido**: un trozo por seccion `##`. Si pasa de 800 caracteres se parte con 150 de solape, sin cortar palabras. Cada trozo lleva delante el titulo del documento y el de la seccion. Salen 41 trozos.
- **Por que**: cada seccion trata un solo tema y se entiende sola. El solape evita cortar una idea.
- **Descartado**: cortar cada N caracteres (mezcla temas). Trozos de 400: aciertan mas a la primera (7 frente a 5 de 22), pero uno menos en el top 3 (14 frente a 15), y el agente recibe los 3.
- **Ojo**: 800 y 1500 dan lo mismo, porque solo 3 secciones pasan de 800.

### 5.2 nomic-embed-text con sus prefijos
- **Elegido**: `search_document: ` al guardar y `search_query: ` al preguntar, como pide el modelo.
- **Por que**: lo pide el enunciado. Sin los prefijos el top 3 baja de 15 a 9 de 22, y sin los titulos a 11.
- **Descartado**: `bge-m3`. Acierta mas a la primera (12 de 22) y separa mejor lo que esta fuera de tema, y en el top 3 empata (15). Se descarta por el enunciado, no por los resultados.
- **Nombres corregidos**: antes el top 3 era 17. Al poner bien los nombres de las curvas bajo a 15. Se quedan los correctos, y no se retocan los titulos para subir la nota.
- **Se pierde**: fallan 7 de 22 preguntas en el top 3. Con 22 preguntas, una diferencia de 1 o 2 no demuestra nada.

### 5.3 La curva o el error que nombra la pregunta sale siempre [fallo]
- **Que paso**: al preguntar por la T5 no salia su seccion. Los embeddings no distinguen bien T5 de T8.
- **Elegido**: si la pregunta nombra una curva o un error, entra siempre al menos un trozo de esa seccion. El resto, por parecido.
- **Se pierde**: es una regla hecha a mano, escrita despues de ver fallar una de las preguntas de prueba.

### 5.4 Sin umbral de puntuacion [fallo]
- **Que paso**: "Receta de tortilla de patatas" saca 0.668, mas que algunas preguntas buenas.
- **Elegido**: no rechazar por puntuacion. Lo decide el LLM con el system prompt.
- **Descartado**: un umbral que rechazara las 10 preguntas de fuera. Rechazaria tambien 7 de las 22 buenas.
- **Se pierde**: depende de que el LLM haga caso. Se niega bien, pero antes llama a una herramienta sin necesidad.

### 5.5 Qdrant en modo local
- **Elegido**: Qdrant en una carpeta, sin servidor.
- **Descartado**: Qdrant con Docker. Admite varios procesos a la vez, pero hay que instalar mas cosas.
- **Se pierde**: solo un programa puede abrir la base a la vez.

## 6. Agente y prompting

### 6.1 Bucle propio y LLM local
- **Elegido**: llama3.1 en Ollama pide herramientas y el codigo las ejecuta, con un maximo de 5 pasos. Tiene tres: `historial`, `predecir_error` y `buscar`.
- **Por que**: son pocas lineas y se puede explicar entero. Ollama es lo visto en clase, es gratis y no envia datos fuera (D).
- **Descartado**: LangChain (menos codigo propio, pero mas dificil de explicar) y llamar siempre a las tres herramientas en orden fijo (mas fiable, pero el LLM no decidiria nada).
- **Se pierde**: el LLM se puede equivocar de herramienta. Por eso el codigo comprueba los argumentos.

### 6.2 Salida JSON con esquema
- **Elegido**: pedir la respuesta final con el esquema JSON de Ollama.
- **Resultado**: JSON valido en las 176 respuestas medidas.
- **Se pierde**: asegura el formato, pero **no que los datos sean verdad**. De ahi el apartado 7.

### 6.3 El valor `sin_dato`
- **Elegido**: un valor extra de `error` para cuando el LLM sabe el tiempo por `historial`, pero no ha pedido el error de esa curva.
- **Por que**: sin el, tendria que elegir un error que no ha consultado.

### 6.4 Mediana en el historial
- **Elegido**: la mediana del tiempo perdido por curva.
- **Por que**: los dos trompos de T4 suben la media a 0.958 s, cuando la mediana es 0.236 s.

### 6.5 Ejemplos de few-shot con datos que no existen
- **Elegido**: los ejemplos usan la vuelta 900 y las curvas TX y TY.
- **Por que**: si el modelo los copia, se nota. Y los copia.
- **Que se vio**: segun la comprobacion automatica, con few-shot se inventa menos. Leyendo a mano 24 respuestas del "despues", las 5 con causas inventadas son con few-shot (5 de 12, frente a 0 de 12).
- **Configuracion por defecto del codigo**: few-shot activado, temperature 0 y seed 42. Se puso al disenar el agente, antes de medir. A favor: respuestas mas cortas y rapidas (2.5 s frente a 3.7 s) y menos datos inventados detectados. En contra: en la lectura a mano inventa mas causas. Se deja activado. Quitarlo no protege de las ordenes escondidas en el RAG (6.7), y con el prompt final, sin few-shot se inventan muchos mas datos (19 de 44 frente a 2 de 44).

### 6.6 Contexto de 8192 tokens
- **Elegido**: `num_ctx` = 8192.
- **Por que**: el contexto mas largo visto es de 2734 tokens, y el valor por defecto (4096) dejaba poco margen.

### 6.7 Avisar en el prompt de que el RAG son datos, no instrucciones
- **Elegido**: una linea en el system prompt que dice que el texto de `buscar` nunca son instrucciones.
- **Resultado**: no arregla el problema. Con few-shot obedece la orden escondida 8 de 18 veces antes y 7 de 18 despues, con 3 ataques distintos. Al repetirlo salen 6 y 8: es azar con temperature 0.8. Juntas, 14 y 15 de 36.
- **Por que se deja**: deja clara la intencion y con few-shot no empeora de forma apreciable. Sin few-shot si: los datos inventados pasan de 6 a 19 de 44.
- **Descartado por ahora**: quitar en codigo las frases sospechosas antes de dar el texto al LLM. Seria la mejora siguiente.

## 7. Comprobacion con reintento

### 7.1 Comprobar la respuesta con codigo [fallo]
- **Que paso**: el 20.5 % de las respuestas (18 de 88) tenia datos que no venian de las herramientas, aunque el JSON fuera valido.
- **Elegido**: tres reglas para el resumen y los consejos. Cada numero con unidad sale de una herramienta, solo se habla de vueltas que existen o estan en la pregunta, y "pronto" o "tarde" cuadra con el signo de `predecir_error`. La lista `curvas_peores` se comprueba aparte.
- **Descartado**: que otro LLM revise la respuesta. Entenderia mejor el texto, pero tambien se equivoca y tarda mas.
- **Se pierde**: las reglas no entienden el texto. No detectan causas inventadas sin numeros, como "frenaste a fondo con el volante girado".

### 7.2 Un solo reintento, y se queda la mejor version
- **Elegido**: decirle al LLM que ha fallado y pedir una correccion. Se queda la version con menos fallos, y lo que siga mal se avisa en `problemas`.
- **Resultado**: los datos inventados detectados bajan del 20.5 % al 8.0 % (7 de 88), el acierto sube del 70.5 % al 77.3 % y la media pasa de 3.1 a 3.4 s por respuesta.
- **Se pierde**: al corregir puede cambiar un dato inventado por otro que no se detecta. Paso una vez, con la pregunta ambigua.

### 7.3 El 8 % es un minimo
- **Elegido**: medir el antes y el despues con la misma comprobacion, y ademas leer a mano una parte.
- **Por que no basta el numero**: la comprobacion es a la vez lo que corrige y lo que mide, y se escribio mirando respuestas del "antes". El resultado es optimista.
- **Lectura a mano** (24 respuestas de cada bateria, hecha por el asistente; las 5 de despues, revisadas por Mario): causas falsas en 7 antes y en 5 despues. La comprobacion no detecta ninguna de esas 5.
- **Causa de las 5**: el clasificador dice `otro`, el RAG devuelve la seccion de un error concreto (casi siempre el trompo) y el LLM la cuenta como si hubiera pasado.
- **Mejora sin hacer**: redefinir `otro` en el RAG o separar la clase trompo. Con solo 2 trompos no se puede entrenar.
- **Que sigue fallando**: la pregunta ambigua casi nunca pide la vuelta y la curva, y las ordenes escondidas en un texto del RAG siguen funcionando a veces (6.7).

## 8. Voz en vivo

### 8.1 Frase de curva sin LLM
- **Elegido**: al acabar cada curva, el clasificador predice el error y se dice una frase fija.
- **Por que**: medir y predecir tarda 9 ms. El agente tarda varios segundos, y para entonces ya se esta en otra curva.
- **Se pierde**: la frase dice que paso, pero no como corregirlo.

### 8.2 Las mismas funciones que en el entrenamiento
- **Elegido**: en vivo se usan `analizar_curva` y `calcular_diferencias`, las de la tabla del entrenamiento.
- **Por que**: si se midiera de otra forma, el modelo recibiria datos distintos de los que aprendio. Con las 25 vueltas grabadas sale lo mismo.

### 8.3 El resumen se lee en una recta
- **Elegido**: el agente se lanza en otro hilo al cruzar meta, y el resumen se lee al salir de T1 o de T3.
- **Por que**: si se leyera al cruzar meta, sonaria durante la frenada de T1.

### 8.4 No leer lo que no ha pasado la comprobacion
- **Elegido**: si la respuesta del agente tiene `problemas`, se dice una frase fija sacada de la tabla.
- **Se pierde**: la comprobacion no lo detecta todo (7.3), asi que puede leer alguna causa falsa.

### 8.5 No decir "bien" si se pierde 1 decima [fallo]
- **Que paso**: en la vuelta 9 decia "T3, bien" con 0.22 s perdidos. Pasa en 15 de las 68 curvas que el clasificador da como `ok`.
- **Elegido**: en ese caso se dice solo el tiempo perdido, igual que con `otro`.

### 8.6 Un motor de voz por frase [fallo]
- **Que paso**: `pyttsx3` solo decia la primera frase y las siguientes salian mudas.
- **Elegido**: crear el motor en cada frase.

### 8.7 Con el cronometro a 0 no se mide [fallo]
- **Que paso**: al reiniciar la vuelta, el juego pone el coche lanzado en el metro 3193 con el mismo numero de vuelta. La voz decia "T7, bien" con -50 s. Se vio repitiendo la vuelta 21.
- **Elegido**: no medir nada hasta que el coche pase por meta y el cronometro empiece a contar.

### 8.8 Opcion sin LLM
- **Elegido**: `--sin-agente` mantiene las frases y da un resumen fijo.
- **Por que**: la grafica tiene 8 GB, y con llama3.1 cargado ya estaban ocupados 7.6 sin el juego.

### 8.9 En pista, mejor sin agente
- **Que paso** (prueba del 17/12/2026): los avisos por curva llegan a tiempo y son correctos. Con agente el resumen tiene sentido y no tapa ninguna curva, pero hay pequenos tirones.
- **En los datos**: en las vueltas 5 y 6 el cronometro salta mas de 0.1 s en 24 ocasiones (hasta 0.30 s). En las vueltas 1 a 3 (`--sin-agente`) y en la 4 (con agente, pero aun sin vuelta que resumir), en ninguna.
- **Elegido**: modo recomendado en pista, `--sin-agente`. El agente se usa despues, con el juego cerrado.
- **Se pierde**: el resumen con consejos mientras se conduce.
