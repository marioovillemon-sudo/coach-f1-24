# Coach F1 24 - Registro de decisiones

Formato: Decision | Por que | Alternativas descartadas

## Diseño inicial (acordado antes de programar)

1. **Telemetria por UDP del propio juego (formato 2024, 127.0.0.1:20777)**
   - Por que: es la fuente oficial del F1 24, gratis, en tiempo real y con todos los datos que necesito (velocidad, freno, acelerador, marcha, G, posicion).
   - Alternativas: capturar pantalla y leer el HUD (lento y poco fiable), usar solo FastF1 (son datos de F1 real, no mios).

2. **Curvas detectadas por zonas de frenada / velocidad minima**
   - Por que: una curva se reconoce porque freno y la velocidad baja; no depende de tener un mapa del circuito.
   - Alternativas: marcar las curvas a mano por distancia en vuelta (mas exacto pero hay que hacerlo por circuito).

3. **Referencias: mejor vuelta + vuelta ideal (mejor paso por cada curva)**
   - Por que: comparar contra mi mismo es justo (mismo coche, mismos reglajes); la ideal enseña cuanto tiempo se pierde por curva.
   - Alternativas: solo F1 real (otro coche/condiciones, lo dejo opcional).

4. **Regresion: tiempo en curva a partir de como se hace la curva**
   - Por que: los pesos dicen cuantas decimas vale cada km/h de minima o cada metro de frenada -> interpretable y util para el coach.

5. **Clasificacion: tipo de error por curva con etiquetas hechas a mano (150-200 curvas)**
   - Por que: datos propios etiquetados por mi; cumple el enunciado de datos propios.
   - Ojo defensa: la clase "ok" sera mayoritaria -> desbalance -> la accuracy engaña, mirar F1/recall por clase.

6. **Coach en dos niveles: voz en pista sin LLM + resumen con LLM al cruzar meta**
   - Por que: el LLM tarda segundos (latencia), en pista hacen falta avisos inmediatos; el clasificador responde en milisegundos.
   - Alternativas: todo con LLM (demasiado lento en pista).

7. **LLM y embeddings locales (llama3.1 + nomic-embed-text en Ollama, Qdrant)**
   - Por que: lo visto en clase, gratis, sin enviar datos fuera.

## Decisiones durante el desarrollo

### Paso 1 - Grabador UDP

8. **Leer solo 3 paquetes: Motion (0), Lap Data (2), Car Telemetry (6)**
   - Por que: son los unicos que traen las columnas que necesito; el resto (daños, neumaticos, clasificacion) se descarta mirando el packetId de la cabecera.
   - Alternativas: guardar todos los paquetes en bruto y decodificar despues (mas datos, mas complejo).

9. **Comprobar packetFormat == 2024 y usar playerCarIndex**
   - Por que: si el juego manda otro formato los bytes no cuadran; cada paquete trae 22 coches y con el indice leo solo el mio.

10. **sessionUID como columna sesion y un CSV por sesion**
    - Por que: identificador unico por sesion, evita mezclar vueltas de dias distintos.

11. **Unir paquetes con "ultimo valor conocido", la fila se crea al llegar Car Telemetry**
    - Por que: simple y lineal; los 3 paquetes llegan casi a la vez, el desfase maximo es 1 frame (~16 ms a 60 Hz). No escribo filas hasta tener los 3 tipos -> sin huecos.
    - Alternativas: juntar por frameIdentifier de la cabecera (exacto, pero hay que guardar paquetes en espera; mas codigo para casi la misma precision).
    - Limite conocido: el desfase depende de la frecuencia de envio configurada en el juego (20/30/60 Hz).
