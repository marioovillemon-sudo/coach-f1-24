# Mejor curva valida de TODAS las sesiones grabadas de un circuito
# Uso: python referencia.py austria
#      python referencia.py austria --rehacer   (si ya existe)
#
# Lee sesiones/austria/sesion_*.csv y guarda sesiones/austria/referencia_austria.csv
# Hay que calcularla UNA vez, con todo grabado y antes de etiquetar: si cambia,
# las etiquetas anteriores quedan comparadas con otra cosa

import argparse
import glob
import os

import pandas as pd

import circuitos
import curvas


def ruta_referencia(carpeta, circuito):
    return os.path.join(carpeta, 'referencia_%s.csv' % circuito)


def calcular(carpeta, circuito):
    # Junta las curvas de todas las sesiones y se queda con la valida mas rapida de cada una
    tablas = []
    for ruta in sorted(glob.glob(os.path.join(carpeta, 'sesion_*.csv'))):
        tabla, _ = curvas.tabla_curvas(pd.read_csv(ruta), circuito)
        print(os.path.basename(ruta), '-', len(tabla), 'curvas')
        if len(tabla) > 0:
            tabla['fichero'] = os.path.basename(ruta)
            tablas.append(tabla)
    if len(tablas) == 0:
        return None
    todas = pd.concat(tablas, ignore_index=True)
    validas = todas[todas['curva_invalida'] == 0]
    mejores = validas.loc[validas.groupby('nombre')['tiempo_curva'].idxmin()]
    return mejores.sort_values('curva')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('circuito', choices=list(circuitos.CIRCUITOS))
    parser.add_argument('--rehacer', action='store_true',
                        help='volver a calcularla aunque ya exista')
    args = parser.parse_args()

    carpeta = os.path.join('sesiones', args.circuito)
    salida = ruta_referencia(carpeta, args.circuito)
    if os.path.exists(salida) and not args.rehacer:
        print('Ya existe', salida)
        print('Si la cambias hay que repasar las etiquetas. Para rehacerla: --rehacer')
        return

    mejores = calcular(carpeta, args.circuito)
    if mejores is None:
        print('No hay vueltas completas en', carpeta)
        return
    mejores.to_csv(salida, index=False)
    print(mejores[['nombre', 'fichero', 'vuelta', 'tiempo_curva']].to_string(index=False))
    for nombre in circuitos.CIRCUITOS[args.circuito]['curvas']:
        if nombre not in mejores['nombre'].values:
            print('Ojo: no hay ninguna', nombre, 'valida')
    print('Referencia guardada en', salida)


if __name__ == '__main__':
    main()
