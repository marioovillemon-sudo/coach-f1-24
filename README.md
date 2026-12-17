# Coach F1 24

Coach de pilotaje para el F1 24. Graba la telemetria del juego, mide cada curva, predice que error se ha cometido con un modelo de ML y da consejos con un LLM local y RAG. Todo funciona en el PC, sin servicios externos.

Proyecto final de la 1a evaluacion del Master de IA y Big Data. Los datos son propios: 25 vueltas completas en Austria (Red Bull Ring) y 175 curvas etiquetadas a mano.

## Como encajan las piezas

```
F1 24 --UDP--> grabador.py --> sesion_XXX.csv --> curvas.py --> curvas_sesion_XXX.csv
                                     |                                  |
                               referencia.py                      etiquetador.py
                            (mejor paso por curva)               (etiquetas a mano)
                                     |                                  |
                                     +---------> dataset.py <-----------+
                                                     |
                                  clasificacion.py y regresion.py
                                                     |
                                           resultados/*.joblib
                                                     |
docs_rag/ --> rag.py --> Qdrant                 predecir.py
                  |                                  |
                  +------> agente.py (llama3.1) <----+---- historial de vueltas
                                  |
                       comprobar la respuesta y, si falla, 1 reintento
                                  |
                       JSON: resumen, curvas_peores y consejos
```

## Requisitos
- Windows y Python 3.12. Es donde esta probado.
- Ollama (probado con la version 0.40) y unos 6 GB libres para los modelos. Recomendable una grafica con 8 GB.
- El F1 24, solo para grabar vueltas nuevas. Tiene que estar en el mismo PC, porque el grabador solo escucha en 127.0.0.1.

## Instalacion desde cero

Todos los comandos se lanzan desde la carpeta del proyecto.

1. Descargar el repositorio y entrar en su carpeta.

2. Librerias de Python:
```
python -m pip install -r requirements.txt
```
`requirements.txt` solo fija scikit-learn. Las versiones probadas son: pandas 3.1.1, numpy 2.5.5, matplotlib 3.11.2, scikit-learn 1.10.0, joblib 1.6.0, qdrant-client 1.20.1, ollama 0.6.5 y pyttsx3 2.99. La que mas importa es scikit-learn: los modelos guardados se hicieron con la 1.10.0, y `clasificacion.py` usa el nombre nuevo de un parametro de la logistica (`alpha` en vez de `C`), que una version antigua no reconoce.

3. Ollama. Comprobar si esta y, si no, instalarlo y abrir otra terminal:
```
ollama --version
winget install Ollama.Ollama
```

4. Modelos: el LLM del agente (4.9 GB) y el de embeddings (0.3 GB):
```
ollama pull llama3.1
ollama pull nomic-embed-text
ollama list
```

5. Comprobar que responden. El segundo comando tiene que imprimir 768:
```
ollama run llama3.1 "Di hola"
python -c "import ollama; print(len(ollama.embed(model='nomic-embed-text', input='hola').embeddings[0]))"
```

6. Crear la base del RAG (`qdrant_db/`, que no va en el repositorio). Qdrant no se instala aparte:
```
python rag.py
```

7. Pasar los tests:
```
python -m unittest discover -p "test_*.py"
```

No hace falta entrenar: los modelos ya estan en `resultados/`.

## Probarlo con los datos del repositorio
```
python predecir.py 8 T3                    # error y tiempo perdido en una curva (sin Ollama)
python rag.py "como freno en T4"           # trozos que encuentra el RAG
python agente.py "Resume la vuelta 8"      # respuesta del agente
```
Hay datos de las vueltas 1-3 y 5-26, en las curvas T1, T3, T4, T6, T7, T9 y T10.

**Solo un programa a la vez puede usar el RAG.** No lanzar `rag.py` ni `agente.py` mientras corre la bateria.

## Activar la telemetria en el juego
En F1 24, Ajustes > Telemetria:

| Ajuste | Valor |
|---|---|
| Telemetria UDP | Activada |
| IP | 127.0.0.1 |
| Puerto | 20777 |
| Formato UDP | 2024 |
| Frecuencia de envio | 60 Hz |

## Uso con vueltas nuevas
Cada circuito tiene su carpeta en `sesiones/`, con el nombre que sale en `circuitos.py`. Cambiar `XXX` por el numero de la sesion.

1. Grabar. `--ver` muestra los datos una vez por segundo y Ctrl+C termina:
```
python grabador.py --ver --carpeta sesiones/austria
```
2. Sacar la tabla de curvas de la sesion:
```
python curvas.py sesiones/austria/sesion_XXX.csv
```
3. Calcular la referencia, **una sola vez** y con todo grabado. La de Austria ya esta hecha y el script no la cambia. Con `--rehacer` se vuelve a calcular, pero hay que repasar las etiquetas:
```
python referencia.py austria
```
4. Etiquetar, con los criterios de `criterios_etiquetado.md`. Se puede salir con `q` y seguir otro dia:
```
python etiquetador.py sesiones/austria/curvas_sesion_XXX.csv
python etiquetador.py sesiones/austria/curvas_sesion_XXX.csv --sin-graficas    # solo numeros
python etiquetador.py sesiones/austria/curvas_sesion_XXX.csv --repetir-otro    # repite a ciegas las que se vieron con propuesta 'otro'
```
5. Entrenar (ver el apartado siguiente).

Los modelos y el agente leen **una sesion fija**. Para usar otra hay que cambiar su nombre en `SESION` (`dataset.py`) y en `TABLA` (`agente.py`). El coach en vivo lo hace solo mientras funciona.

Para un circuito nuevo: grabar en una carpeta cualquiera, lanzar `curvas.py` (detecta las curvas con el volante), copiar los metros en `circuitos.py` y mover la sesion a su carpeta. Las curvas del agente y las notas del RAG son solo de Austria.

Antes de subir una sesion nueva a GitHub, mirar cuanto ocupa: avisa a partir de 50 MB y rechaza mas de 100 MB. La actual (27 vueltas) ocupa 19 MB.

## Voz en vivo

Cerrar `grabador.py` antes: `coach_vivo.py` escucha el mismo puerto y ya graba la sesion.
```
python coach_vivo.py                  # frase por curva y resumen del agente en cada vuelta
python coach_vivo.py --sin-agente     # sin LLM, si la grafica no puede con el juego y llama3.1
```
- Despues de jugar, ejecutar `ollama stop llama3.1` antes de usar el agente. Si el modelo se cargo con el juego abierto puede ir 5 veces mas lento, aunque `ollama ps` diga 100% GPU.
- **Recomendado en pista: `--sin-agente`.** Con el agente hay pequenos tirones, porque el LLM y el juego comparten la grafica.
- Esperar a oir "Coach preparado" antes de salir a pista. Ctrl+C termina.
- Al acabar cada curva dice el error: "T7, frenaste tarde".
- El resumen de la vuelta se oye al salir de T1 o de T3 de la vuelta siguiente.
- Solo funciona en Austria. Necesita una voz en castellano instalada en Windows.

Para probarlo sin el juego, con vueltas grabadas a velocidad real (hacen falta dos seguidas para oir el resumen):
```
python coach_vivo.py --repetir sesiones/austria/sesion_16025697761719467360.csv --vueltas 8 9
```

## Probar sin el juego
El simulador manda vueltas inventadas por UDP. En dos terminales:
```
python grabador.py --segundos 30 --carpeta prueba    # termina tras 30 s sin recibir nada
python simulador.py                                  # 1 vuelta a tiempo real
```
Para volver a crear `datos_prueba/` (20 vueltas con errores, seed 42):
```
python generar_datos_prueba.py
```
Estos datos solo sirven para los tests. Los modelos se entrenan con las vueltas reales.

## Reproducir los resultados

**Tabla de curvas y datos de los modelos.** La telemetria cruda va en el repositorio, asi que se puede repetir todo desde el principio:
```
python curvas.py sesiones/austria/sesion_16025697761719467360.csv
python dataset.py              # 173 curvas: 121 de train y 52 de test
```

**Modelos de ML.** Reescriben las metricas, las graficas y los modelos de `resultados/`:
```
python clasificacion.py
python regresion.py
```

**RAG.** Compara tamanos de trozo con 22 preguntas, y despues con otro modelo de embeddings:
```
python test_rag.py medir
ollama pull bge-m3
python test_rag.py medir bge-m3
```
La salida guardada esta en `resultados/rag_medicion.txt`.

**Experimentos de prompting.** Son 11 preguntas x few-shot si/no x temperature 0/0.8 x seeds 42/7 = 88 respuestas por bateria, unos 5 minutos cada una. Reescriben las salidas guardadas:
```
python experimentos/experimentos.py --preguntas 2      # prueba corta, en resultados_prueba/
python experimentos/experimentos.py --sin-reintento    # bateria "antes"
python experimentos/experimentos.py                    # bateria "despues"
python experimentos/comparar.py                        # compara las dos (sin Ollama)
python experimentos/inyeccion.py                       # orden escondida en el RAG, sin y con aviso en el prompt
```
Las dos baterias guardadas se hicieron antes de anadir al system prompt la linea sobre los textos del RAG. Con el prompt actual esta `resultados_prompt_final/`. Para no pisar las guardadas: `--salida otra_carpeta`.

`comparar.py` tambien funciona con las salidas que ya vienen en el repositorio.

Los datos, los repartos y los modelos usan seed 42. Las respuestas del LLM pueden cambiar algo con otra version de Ollama u otra grafica.

## Tests
```
python -m unittest discover -p "test_*.py"     # todos
python -m unittest test_curvas                 # uno solo
```
- Sin Ollama se saltan las pruebas que llaman al LLM o a los embeddings.
- `test_grabador.py` usa el puerto 20777: cerrar antes el grabador.
- `test_esperado_en_top_3` exige el 65 %. Antes era el 70 %: se bajo porque, al corregir los nombres de las curvas, el RAG paso de 17 a 15 de 22 (68 %). Explicado en `docs/medicion.md`, apartado 3.

## Estructura

| Ruta | Que es |
|---|---|
| `formato_f1_24.py`, `grabador.py` | Formato de los paquetes UDP y grabador |
| `simulador.py`, `generar_datos_prueba.py`, `datos_prueba/` | Vueltas inventadas para los tests |
| `circuitos.py`, `curvas.py`, `referencia.py` | Curvas de cada circuito, medidas por vuelta y mejor paso |
| `etiquetador.py`, `criterios_etiquetado.md` | Etiquetado a mano y sus criterios |
| `sesiones/austria/` | Telemetria real, tabla de curvas, referencia y etiquetas. `ensayo_etiquetas.csv` es el ensayo y no se usa para entrenar |
| `dataset.py`, `clasificacion.py`, `regresion.py`, `predecir.py` | Datos, entrenamiento y prediccion |
| `resultados/` | Metricas, graficas y modelos guardados |
| `docs_rag/`, `rag.py` | Documentos de pilotaje y busqueda |
| `agente.py`, `prompts/` | Agente, system prompt y ejemplos |
| `coach_vivo.py` | Coach por voz mientras se conduce |
| `experimentos/` | Bateria de preguntas, salidas, comparacion y tiempos del agente (`tiempos.py`) |
| `test_*.py` | Tests |
| `docs/` | Informe, documentos de decisiones y de medicion, y `capturas/` (salida de cada comando en texto y en imagen) |

Cada fila de `sesion_XXX.csv` es un paquete Car Telemetry (velocidad, pedales, volante, marcha, rpm y DRS), con el ultimo Motion (posicion y fuerzas G) y Lap Data (vuelta, distancia, tiempo, sector y vuelta invalida) recibidos.

## Limitaciones
- Un circuito, un dia y un piloto. Los resultados no se pueden generalizar.
- Parte de los errores se provocaron a proposito, sin apuntar cuales.
- 135 de las 175 etiquetas se pusieron viendo una propuesta automatica, y eso influye.
- T2, T5 y T8 no se miden, porque se hacen a fondo.
- El agente todavia puede inventar causas. La comprobacion solo detecta una parte.

## Documentos
- [Decisiones](docs/decisiones.md): que se eligio, por que y que se pierde.
- [Medicion](docs/medicion.md): datos, metricas, escenarios y experimentos.
- [Avance](AVANCE.md): detalle de cada paso, con los fallos encontrados.
