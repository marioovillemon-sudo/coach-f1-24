# Coach F1 24 - Proyecto final 1a evaluacion

Alumno: Mario Villegas Mondejar - Master IA y Big Data (Colegio Joyfe)
Profesor: Andres Piñeros. Cuenta para "Modelos de IA" (LLM/agente/RAG) y "Sistemas de Aprendizaje Automatico" (ML clasico).

## Estilo (obligatorio)
- Responder siempre en castellano.
- Codigo de alumno de master: simple, lineal, comentarios cortos en castellano sin tildes, solo tecnicas vistas en clase (sklearn, pandas, Ollama, Qdrant).
- Explicarme cada paso ANTES de hacerlo y esperar mi OK.
- Tengo que poder defenderlo en vivo y hacer cambios delante del profe: nada de magia que no entienda.

## Requisitos del enunciado
1. RAG: Qdrant + embeddings locales (nomic-embed-text en Ollama). Chunking documentado.
2. Prompting de control: system prompt + few-shot + salida estructurada (JSON), con experimentos comparativos (seed y temperature distintos, antes/despues).
3. ML que forme parte del flujo del agente (herramienta), con datos propios:
   - Regresion (lineal, polinomica, arbol, red): MSE, R2 y pesos aprendidos.
   - Clasificacion (logistica, arbol, red, multiclase): matriz de confusion, accuracy, precision, recall, F1, train/test separado y explicar por que la accuracy engaña si hay desbalance.
4. Medicion: datos (que, como, de donde), todas las metricas, minimo 3 escenarios (consulta tipica, sin contexto, malintencionada/ambigua, caso limite del ML) con resultado, captura y analisis, experimentos de prompting, bateria de preguntas reproducible con script y tasa de acierto por bloque.
5. Entrega: Villegas_Mario_FinEvalIA.pdf (informe), documento de decisiones, documento de medicion, repo GitHub con codigo, seeds, datos, tests y resultados, y README para montarlo desde cero.

## Diseño acordado
- Telemetria: el F1 24 manda UDP a 127.0.0.1:20777, formato 2024 (Ajustes > Telemetria). Grabador en Python que guarda por muestra: sesion, vuelta, distancia en vuelta, tiempo, sector, vuelta invalida, velocidad, acelerador, freno, volante, marcha, RPM, DRS, G lateral y longitudinal, posicion X/Z.
- Referencias: mi mejor vuelta, mi vuelta ideal (mejor paso por cada curva) y opcional F1 real con FastF1.
- Curvas: se detectan por zonas de frenada/velocidad minima. Por curva: punto de frenada, velocidad de entrada, velocidad minima, punto de gas a fondo, tiempo en la curva.
- ML:
  - Regresion: tiempo en curva a partir de como se hace la curva (pesos interpretables).
  - Clasificacion: error en la curva (ok, frenada tardia, frenada temprana, gas tarde, sobrevelocidad/subviraje...) con etiquetas HECHAS A MANO por mi (150-200 curvas) con una herramienta que muestra las graficas.
- Coach en dos niveles:
  1. En pista: avisos cortos por voz (pyttsx3) con el clasificador, sin LLM (latencia).
  2. Al cruzar meta: resumen de la vuelta con el agente LLM (llama3.1 en Ollama) que usa los modelos, el RAG (tecnica de pilotaje, reglajes F1 24, notas curva a curva de 2-3 circuitos) y el historial.
- Datos: 40-60 vueltas mias en 1-2 circuitos.

## Orden de trabajo
1. Grabador de telemetria UDP + script para probarlo sin el juego.
2. Detector de curvas y tabla de curvas por vuelta.
3. Herramienta de etiquetado manual.
4. Modelos de ML + metricas.
5. RAG (documentos, chunking, Qdrant).
6. Agente + herramientas + prompting.
7. Coach en vivo por voz.
8. Bateria de preguntas, experimentos y documentos.
