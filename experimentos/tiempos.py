# Cuanto tarda el agente con el modelo ya cargado: 5 preguntas de la bateria, seguidas
# Uso: python experimentos/tiempos.py
# Guarda experimentos/tiempos.csv. Cerrar antes el juego y lo que use la grafica

import json
import os
import subprocess
import sys

import ollama
import pandas as pd

CARPETA = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(CARPETA))  # para importar agente.py
import agente

PREGUNTAS = ['tipica_curva', 'resumen_vuelta', 'tecnica', 'sin_contexto', 'trompo']


def memoria():
    # MB de la grafica en uso, los de todos los programas juntos
    orden = ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits']
    return int(subprocess.run(orden, capture_output=True, text=True).stdout)


def main():
    with open(os.path.join(CARPETA, 'preguntas.json'), encoding='utf-8') as f:
        casos = {c['id']: c['pregunta'] for c in json.load(f)}
    partes = []

    def chat(**datos):
        # Igual que ollama.chat, pero apunta lo que dice Ollama que ha tardado
        r = ollama.chat(**datos)
        partes.append([r['load_duration'] / 1e9, r['prompt_eval_duration'] / 1e9,
                       r['eval_duration'] / 1e9, r['eval_count']])
        return r

    agente.preguntar(casos['tipica_curva'])    # carga los modelos, no se cuenta
    filas = []
    for nombre in PREGUNTAS:
        partes.clear()
        r = agente.preguntar(casos[nombre], chat=chat)
        carga, leer, escribir, tokens = [sum(p) for p in zip(*partes)]
        filas.append({'pregunta': nombre, 'segundos': r['segundos'], 'llamadas_llm': len(partes),
                      'cargar': round(carga, 2), 'leer': round(leer, 2), 'escribir': round(escribir, 2),
                      'tokens': tokens, 'tokens_por_s': round(tokens / escribir, 1), 'memoria_mb': memoria()})
    df = pd.DataFrame(filas)
    df.to_csv(os.path.join(CARPETA, 'tiempos.csv'), index=False)
    print(df.to_string(index=False))
    print('Media: %.2f s' % df['segundos'].mean())


if __name__ == '__main__':
    main()
