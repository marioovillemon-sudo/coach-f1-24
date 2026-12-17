# Compara la bateria sin reintento (antes) y con reintento (despues)
# Uso: python experimentos/comparar.py
# Las dos se miden con la misma comprobacion, la de agente.py
# Guarda experimentos/comparacion.csv

import json
import os
import sys

import pandas as pd

CARPETA = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(CARPETA))  # para importar agente.py
import agente


def leer(nombre):
    filas = []
    with open(os.path.join(CARPETA, nombre, 'salidas.jsonl'), encoding='utf-8') as f:
        for linea in f:
            r = json.loads(linea)
            respuesta, problemas = agente.comprobar(r['texto'], r['herramientas'], r['pregunta'])
            filas.append({'few_shot': r['few_shot'], 'temperature': r['temperature'],
                          'seed': r['seed'], 'id': r['id'], 'inventa': len(problemas) > 0,
                          'acierto': r['acierto'], 'segundos': r['segundos'], 'problemas': problemas})
    return pd.DataFrame(filas)


def main():
    claves = ['few_shot', 'temperature', 'seed', 'id']
    juntas = leer('resultados_antes').merge(leer('resultados_despues'), on=claves,
                                            suffixes=('_antes', '_despues'))
    columnas = [m + '_' + cuando for m in ['inventa', 'acierto', 'segundos']
                for cuando in ['antes', 'despues']]
    tabla = juntas.groupby(['few_shot', 'temperature'])[columnas].mean()
    tabla.loc[('todas', ''), :] = juntas[columnas].mean()
    tabla.insert(0, 'respuestas', list(juntas.groupby(['few_shot', 'temperature']).size()) + [len(juntas)])
    tabla.round(3).to_csv(os.path.join(CARPETA, 'comparacion.csv'))
    print(tabla.round(3).to_string())

    print('\nRespuestas con datos inventados por pregunta')
    print(juntas.groupby('id')[['inventa_antes', 'inventa_despues']].sum().to_string())
    print('\nSiguen mal despues del reintento:')
    for _, r in juntas[juntas['inventa_despues']].iterrows():
        print(' ', r['id'], 'few_shot=%s t=%s seed=%s' % (r['few_shot'], r['temperature'], r['seed']),
              r['problemas_despues'])


if __name__ == '__main__':
    main()
