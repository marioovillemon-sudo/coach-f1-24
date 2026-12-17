# Paso 4: herramienta de ML para el agente
# Usa los modelos guardados en resultados/ (antes: python clasificacion.py y python regresion.py)
# Uso: python predecir.py 8 T1

import os
import sys

import joblib
import pandas as pd

import dataset


def predecir_error(vuelta, curva):
    # Error de una curva segun el clasificador, con lo que cambia respecto a la mejor
    tabla = dataset.cargar_tabla()
    fila = tabla[(tabla['vuelta'] == vuelta) & (tabla['nombre'] == curva)]
    if len(fila) == 0:
        return {'error': None, 'motivo': 'no hay datos de la vuelta %s en la curva %s' % (vuelta, curva)}
    if fila['d_gas'].isna().any():
        return {'error': None, 'motivo': 'en esta curva no se llega a dar gas a fondo y no se puede medir'}

    clasificador = joblib.load(os.path.join(dataset.RESULTADOS, 'clasificador.joblib'))
    regresor = joblib.load(os.path.join(dataset.RESULTADOS, 'regresor.joblib'))
    error = clasificador['modelo'].predict(fila[clasificador['columnas']])[0]
    estimado = regresor['modelo'].predict(fila[regresor['columnas']])[0]

    f = fila.iloc[0]
    return {
        'vuelta': int(vuelta), 'curva': curva, 'error': str(error),
        'tiempo_perdido': round(float(f['d_tiempo']), 3),       # medido
        'tiempo_estimado': round(float(estimado), 3),           # segun la regresion
        'diferencias': {
            'frenada_m': None if pd.isna(f['punto_frenada']) else round(float(f['d_frenada']), 1),
            'entrada_kmh': round(float(f['d_entrada']), 1),
            'minima_kmh': round(float(f['d_minima']), 1),
            'gas_m': round(float(f['d_gas']), 1)}}


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('Uso: python predecir.py vuelta curva')
    else:
        print(predecir_error(int(sys.argv[1]), sys.argv[2]))
