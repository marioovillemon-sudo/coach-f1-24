# Paso 4: modelos de ML

**Objetivo**: un clasificador del error en cada curva y una regresion del tiempo perdido, que el agente usara como herramientas.

## Antes de entrenar
- Se usan las 175 etiquetas de Mario tal cual. No se repite ninguna, y ninguna la pone otro modelo: se estaria evaluando contra otro modelo y no contra su criterio.
- Los 2 trompos (T4, vueltas 14 y 25) son `otro`.
- `entrar_pasado` se une a `frenar_tarde` solo en el modelo: frenan igual o mas tarde y entran mas rapido. Los CSV de etiquetas no se tocan.
- `otro` se queda como clase: el coach necesita poder decir "pierdes tiempo, pero no se por que".
- Quedan 5 clases.

## Datos (`dataset.py`)
- Una fila por curva, con la diferencia respecto a la referencia: frenada, entrada, minima, punto de la minima y gas.
- Columna `frena` (1/0) para las curvas sin frenada; su diferencia de frenada se pone a 0. La unica curva sin gas a fondo se quita.
- No entran como variables la propuesta, la vuelta ni si es invalida.

## Reparto train/test
- Aleatorio 70/30 con `train_test_split`, `random_state=42` y estratificado por etiqueta.
- El mismo reparto para clasificacion y regresion.
- El escalado se ajusta solo con train. Los modelos se eligen con validacion cruzada en train y el test se usa una vez, al final.

## Clasificacion (`clasificacion.py`)
- Dos bases: decir siempre la clase mayoritaria y los umbrales de `criterios_etiquetado.md`.
- Modelos: logistica, arbol y red pequena, con seed 42.
- Accuracy, precision, recall, F1 por clase, F1 macro y matriz de confusion. Explicar por que la accuracy engana.
- Probar con y sin el tiempo perdido, porque `ok` casi se define por el.

## Analisis aparte: las 40 a ciegas
- Muchas de las 40 caen en train, asi que no se pueden evaluar con el modelo ya entrenado: haria trampa.
- Se usa validacion cruzada (`cross_val_predict`): cada curva la predice un modelo que no la ha visto.
- Se compara el acierto en las 40 a ciegas y en las demas, junto al de los umbrales (45 % en las 40, con las 6 clases originales).
- Si en las 40 acierta bastante menos, el modelo ha aprendido los umbrales mas que el criterio de Mario.

## Analisis aparte: sin las 41 con propuesta `otro` vista
- Se entrena con y sin esas 41 curvas y se comparan las metricas en las mismas curvas, para medir el sesgo de la propuesta.
- Control: quitar 41 curvas al azar. Si empeora igual, el efecto es tener menos datos y no el sesgo.
- Ojo: 29 de los 37 `otro` estan en esas 41, asi que sin ellas casi desaparece esa clase.

## Regresion (`regresion.py`)
- Predice el tiempo perdido sin usar ningun tiempo como entrada.
- Lineal, polinomica de grado 2, arbol y red: MSE, R2 y pesos con variables escaladas.
- Sin los 2 trompos, que pierden 6-8 s y dominarian el MSE. Se dira en el informe.

## Entrega
- `resultados/`: metricas en CSV, graficas y modelos guardados. Un test por script. Todo en `AVANCE.md`.
- Libreria nueva: `scikit-learn`.

## Limites
- Unas 53 curvas de test: cada acierto vale casi 2 puntos, asi que diferencias pequenas no significan nada. Las clases pequenas tendran solo 5 o 6 casos.
- Con reparto aleatorio, curvas de la misma vuelta caen en train y en test.
- Parte de las etiquetas se hizo viendo la propuesta, y eso favorece a los umbrales.
- Un solo circuito, un dia y un piloto: no se puede generalizar.
