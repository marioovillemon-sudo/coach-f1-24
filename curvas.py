# Paso 2: detector de curvas y tabla de curvas por vuelta
# Uso: python curvas.py datos_prueba/sesion_XXX.csv
#      python curvas.py sesiones/austria/sesion_XXX.csv
# Si la carpeta es un circuito de circuitos.py usa sus curvas fijas (T1, T3...)
# Si no, las detecta con el volante (C1, C2...)
# Guarda la tabla en la misma carpeta como curvas_sesion_XXX.csv

import os
import sys

import numpy as np
import pandas as pd

import circuitos

PASO = 5.0              # metros entre puntos del perfil medio
UMBRAL_VOLANTE = 0.1    # |volante| por encima de esto = curva
MIN_LARGO = 20.0        # una curva debe medir al menos esto (m)
UNIR_HUECO = 30.0       # dos curvas separadas por menos de esto se unen (m)
ANTES = 200.0           # metros antes de la curva donde buscar la frenada
DESPUES = 100.0         # metros despues de la curva donde buscar el gas
UMBRAL_FRENO = 0.1
UMBRAL_GAS = 0.95


def limpiar_vueltas(df, longitud=None):
    # Devuelve {vuelta: datos} solo con vueltas completas y sin flashbacks
    # longitud: la del circuito; si no se sabe, la distancia maxima grabada
    if longitud is None:
        longitud = df['distancia_vuelta'].max()
    vueltas = {}
    for num, g in df.groupby('vuelta'):
        g = g.sort_values('frame')
        g = g[g['distancia_vuelta'] >= 0]
        # Flashback: la distancia vuelve atras. Nos quedamos con el ultimo intento:
        # una fila vale si ninguna fila posterior tiene menos distancia
        minimo_desde_aqui = g['distancia_vuelta'][::-1].cummin()[::-1]
        g = g[g['distancia_vuelta'] <= minimo_desde_aqui]
        if len(g) == 0 or g['distancia_vuelta'].max() < 0.95 * longitud:
            continue  # vuelta incompleta
        vueltas[num] = g.reset_index(drop=True)
    return vueltas, longitud


def detectar_curvas(vueltas, longitud):
    # Curvas = zonas donde la mediana de |volante| entre vueltas supera el umbral
    puntos = np.arange(0, longitud, PASO)
    perfiles = []
    for g in vueltas.values():
        perfiles.append(np.interp(puntos, g['distancia_vuelta'], g['volante'].abs()))
    mediana = np.median(perfiles, axis=0)

    zonas = []
    inicio = None
    for i in range(len(puntos)):
        if mediana[i] > UMBRAL_VOLANTE and inicio is None:
            inicio = puntos[i]
        if mediana[i] <= UMBRAL_VOLANTE and inicio is not None:
            zonas.append([inicio, puntos[i]])
            inicio = None
    if inicio is not None:
        zonas.append([inicio, puntos[-1]])

    # Unir zonas muy cercanas (una curva con un pequeno enderezamiento)
    unidas = []
    for z in zonas:
        if unidas and z[0] - unidas[-1][1] < UNIR_HUECO:
            unidas[-1][1] = z[1]
        else:
            unidas.append(z)

    return [z for z in unidas if z[1] - z[0] >= MIN_LARGO]


def ventanas(curvas, longitud):
    # Ventana de analisis de cada curva: [inicio - ANTES, fin + DESPUES]
    # recortada para no meterse en la curva anterior ni en la siguiente
    resultado = []
    for k, (inicio, fin) in enumerate(curvas):
        a = max(0.0, inicio - ANTES)
        b = min(longitud, fin + DESPUES)
        if k > 0:
            a = max(a, curvas[k - 1][1])
        if k < len(curvas) - 1:
            b = min(b, curvas[k + 1][0])
        resultado.append((a, b))
    return resultado


def analizar_curva(g, inicio, fin, a, b):
    # Metricas de una curva en una vuelta, buscando dentro de la ventana [a, b]
    d = g['distancia_vuelta']
    zona = g[(d >= a) & (d <= b)]
    if len(zona) < 5:
        return None

    # Frenada: primer punto donde se pisa el freno (antes no estaba pisado)
    # Si la ventana empieza ya frenando, esa frenada es de la curva anterior
    # Si empieza despues del final de la curva, es de la siguiente
    pisado = zona['freno'] > UMBRAL_FRENO
    antes_pisado = pisado.shift(fill_value=True)
    frenadas = zona[pisado & ~antes_pisado & (zona['distancia_vuelta'] <= fin)]
    punto_frenada = frenadas['distancia_vuelta'].iloc[0] if len(frenadas) else np.nan

    vel_entrada = np.interp(inicio, d, g['velocidad'])

    # Velocidad minima: solo dentro de la curva (en la ventana puede haber
    # trozos lentos de la salida de la curva anterior)
    dentro = zona[(zona['distancia_vuelta'] >= inicio) & (zona['distancia_vuelta'] <= fin)]
    if len(dentro) == 0:
        return None
    pos_min = dentro['velocidad'].idxmin()
    vel_minima = zona['velocidad'].loc[pos_min]
    punto_minima = zona['distancia_vuelta'].loc[pos_min]

    # Gas a fondo: primer punto despues de donde menos se acelera en la curva
    # (no desde la velocidad minima: en curvas rapidas llega despues del gas)
    # Si el minimo se repite (frenada larga, dos levantadas) vale el ultimo
    minimo_gas = dentro['acelerador'].min()
    pos_gas_min = dentro[dentro['acelerador'] == minimo_gas].index[-1]
    despues = zona.loc[pos_gas_min:]
    gas = despues[despues['acelerador'] >= UMBRAL_GAS]
    punto_gas = gas['distancia_vuelta'].iloc[0] if len(gas) else np.nan

    # Tiempo entre los dos extremos de la ventana (misma distancia en todas las vueltas)
    tiempo_curva = np.interp(b, d, g['tiempo']) - np.interp(a, d, g['tiempo'])

    # Invalida solo si el juego ya la marcaba al acabar la ventana de la curva
    curva_invalida = int(zona['vuelta_invalida'].iloc[-1])

    return {
        'curva_invalida': curva_invalida,
        'punto_frenada': round(punto_frenada, 1),
        'vel_entrada': round(vel_entrada, 1),
        'vel_minima': vel_minima,
        'punto_minima': round(punto_minima, 1),
        'punto_gas': round(punto_gas, 1),
        'tiempo_curva': round(tiempo_curva, 3),
    }


def tabla_curvas(df, circuito=None):
    if circuito is not None:
        # Circuito conocido: curvas fijas, iguales en todas las sesiones
        datos = circuitos.CIRCUITOS[circuito]
        vueltas, longitud = limpiar_vueltas(df, datos['longitud'])
        nombres = list(datos['curvas'].keys())
        curvas = list(datos['curvas'].values())
    else:
        vueltas, longitud = limpiar_vueltas(df)
        curvas = detectar_curvas(vueltas, longitud)
        nombres = ['C%d' % (k + 1) for k in range(len(curvas))]
    limites = ventanas(curvas, longitud)
    filas = []
    for num, g in vueltas.items():
        for k, (inicio, fin) in enumerate(curvas):
            a, b = limites[k]
            metricas = analizar_curva(g, inicio, fin, a, b)
            if metricas is None:
                continue
            fila = {'vuelta': num, 'curva': k + 1,
                    'nombre': nombres[k]}
            fila.update(metricas)
            # Metros de la curva y de su ventana, para dibujarla en el etiquetador
            fila.update({'inicio': round(inicio, 1), 'fin': round(fin, 1),
                         'ventana_a': round(a, 1), 'ventana_b': round(b, 1)})
            filas.append(fila)
    return pd.DataFrame(filas), curvas


def main():
    if len(sys.argv) < 2:
        print('Uso: python curvas.py fichero_sesion.csv')
        return
    ruta = sys.argv[1]
    circuito = circuitos.circuito_de(ruta)
    df = pd.read_csv(ruta)
    tabla, curvas = tabla_curvas(df, circuito)

    if len(tabla) == 0:
        print('No hay vueltas completas')
        return

    print('Curvas fijas de ' + circuito if circuito else 'Curvas detectadas')
    for k, (inicio, fin) in enumerate(curvas):
        nombre = tabla[tabla['curva'] == k + 1]['nombre'].iloc[0]
        print('  %-4s %6.0f m - %6.0f m' % (nombre, inicio, fin))

    salida = os.path.join(os.path.dirname(ruta), 'curvas_' + os.path.basename(ruta))
    tabla.to_csv(salida, index=False)
    print(tabla.to_string(index=False))
    print('Tabla guardada en', salida)


if __name__ == '__main__':
    main()
