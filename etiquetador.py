# Paso 3: herramienta de etiquetado manual de curvas por consola
# Uso: python etiquetador.py datos_prueba/curvas_sesion_XXX.csv
#      python etiquetador.py datos_prueba/curvas_sesion_XXX.csv --sin-graficas
#      python etiquetador.py sesiones/austria/curvas_sesion_XXX.csv --repetir-otro
#
# Muestra cada curva de cada vuelta comparada con la mejor valida y pide una etiqueta.
# La mejor sale de referencia_<circuito>.csv (todas las sesiones, ver referencia.py)
# o, si la carpeta no es de un circuito, de la propia sesion.
# Propone una etiqueta con los umbrales de criterios_etiquetado.md:
# Enter la acepta y un numero la cambia. Las primeras 40 van a ciegas (sin ver la
# propuesta), para medir despues si verla influye.
# Las etiquetas se guardan fila a fila en etiquetas_sesion_XXX.csv.
# Si se sale a medias, al volver sigue donde iba.
# --repetir-otro: vuelve a pedir, a ciegas, las curvas donde se vio la propuesta otro.
# Se guardan en repetidas_sesion_XXX.csv y las etiquetas originales no se tocan.

import argparse
import csv
import os
import random

import matplotlib.pyplot as plt
import pandas as pd

import circuitos
import curvas
import referencia

ETIQUETAS = {
    '0': 'ok',
    '1': 'frenar_tarde',
    '2': 'frenar_pronto',
    '3': 'gas_tarde',
    '4': 'entrar_pasado',
    '5': 'otro',
}
COLUMNAS_ETIQUETAS = ['vuelta', 'curva', 'nombre', 'propuesta', 'etiqueta', 'a_ciegas']

# Umbrales de la propuesta (los mismos que en criterios_etiquetado.md)
# Siempre esta curva menos la mejor
OK_TIEMPO = 0.05          # s: si pierde menos, ok
TARDE_FRENADA = 10        # m mas tarde
PRONTO_FRENADA = -3       # m antes...
PRONTO_ENTRADA = -5       # ...y km/h mas lento al entrar
PASADO_FRENADA = 10       # m: frena en su sitio (+-)...
PASADO_ENTRADA = 10       # ...entra estos km/h mas rapido...
PASADO_MINIMA = -5        # ...y la minima baja estos km/h
TARDE_GAS = 15            # m mas tarde

N_CIEGAS = 40
SEED = 42

# Graficas: (columna del CSV, titulo del eje)
GRAFICAS = [('velocidad', 'km/h'), ('freno', 'freno'),
            ('acelerador', 'acelerador'), ('volante', 'volante')]


def ruta_etiquetas(ruta_tabla):
    nombre = os.path.basename(ruta_tabla).replace('curvas_', 'etiquetas_', 1)
    return os.path.join(os.path.dirname(ruta_tabla), nombre)


def cargar_vueltas(carpeta, fichero):
    # Telemetria de una sesion: {vuelta: datos}
    vueltas, _ = curvas.limpiar_vueltas(pd.read_csv(os.path.join(carpeta, fichero)))
    return vueltas


def cargar_hechas(ruta):
    # Conjunto de (vuelta, nombre) ya etiquetadas
    # Por nombre y no por numero: el numero cambia si cambia la deteccion
    if not os.path.exists(ruta):
        return set()
    hechas = pd.read_csv(ruta)
    return set(zip(hechas['vuelta'], hechas['nombre']))


def mejores_por_curva(tabla):
    # Para cada curva (por nombre), la fila de la vuelta mas rapida en esa curva
    # Solo cuentan las validas (salirse de pista puede dar ventaja)
    validas = tabla[tabla['curva_invalida'] == 0]
    mejores = {}
    for nombre, g in validas.groupby('nombre'):
        mejores[nombre] = g.loc[g['tiempo_curva'].idxmin()]
    return mejores


def proponer(fila, mejor):
    # Etiqueta segun los umbrales y el motivo. Si cumple varios errores gana
    # el que pasa antes en la curva: frenada, entrada y al final gas
    if mejor is None:
        return 'otro', 'sin curva valida para comparar'
    tiempo = fila['tiempo_curva'] - mejor['tiempo_curva']
    frenada = fila['punto_frenada'] - mejor['punto_frenada']  # nan si no frena
    entrada = fila['vel_entrada'] - mejor['vel_entrada']
    minima = fila['vel_minima'] - mejor['vel_minima']
    gas = fila['punto_gas'] - mejor['punto_gas']

    if tiempo < OK_TIEMPO:
        return 'ok', 'tiempo %+.3f s' % tiempo
    if frenada > TARDE_FRENADA:
        return 'frenar_tarde', 'frenada %+.1f m' % frenada
    if frenada < PRONTO_FRENADA and entrada < PRONTO_ENTRADA:
        return 'frenar_pronto', 'frenada %+.1f m, entrada %+.1f km/h' % (frenada, entrada)
    if abs(frenada) <= PASADO_FRENADA and entrada > PASADO_ENTRADA and minima < PASADO_MINIMA:
        return 'entrar_pasado', 'entrada %+.1f km/h, minima %+.1f km/h' % (entrada, minima)
    if gas > TARDE_GAS:
        return 'gas_tarde', 'gas %+.1f m' % gas
    return 'otro', 'pierde %.3f s sin cumplir ningun umbral' % tiempo


def elegir_ciegas(tabla, cuantas):
    # Curvas a ciegas al azar, siempre las mismas por la seed
    claves = list(zip(tabla['vuelta'], tabla['nombre']))
    return random.Random(SEED).sample(claves, min(cuantas, len(claves)))


def elegir_repetidas(ruta):
    # Curvas donde se vio la propuesta otro, mezcladas con la seed
    # (a ciegas no cuentan: ahi no se vio la propuesta)
    hechas = pd.read_csv(ruta)
    vistas = hechas[(hechas['propuesta'] == 'otro') & (hechas['a_ciegas'] == 0)]
    claves = list(zip(vistas['vuelta'], vistas['nombre']))
    random.Random(SEED).shuffle(claves)
    return claves


def pedir_etiqueta(propuesta, a_ciegas, leer):
    # Devuelve la etiqueta, 's' (saltar) o 'q' (salir)
    # Enter acepta la propuesta, salvo a ciegas o si la propuesta es otro
    while True:
        respuesta = leer('Etiqueta: ').strip().lower()
        if respuesta in ('s', 'q'):
            return respuesta
        if respuesta in ETIQUETAS:
            return ETIQUETAS[respuesta]
        if respuesta == '' and not a_ciegas and propuesta != 'otro':
            return propuesta
        print('Opcion no valida: escribe un numero, s o q')


def mostrar(fila, mejor):
    print()
    print('=' * 60)
    print('Vuelta %d - Curva %d (%s)%s' % (fila['vuelta'], fila['curva'], fila['nombre'],
                                         '  (INVALIDA)' if fila['curva_invalida'] else ''))
    if mejor is None:
        print('(sin ninguna vuelta valida para comparar en esta curva)')
        mejor = {}
    print('%-16s %10s %10s %10s' % ('', 'esta', 'mejor', 'dif'))
    for columna, unidad in [('punto_frenada', 'm'), ('vel_entrada', 'km/h'),
                            ('vel_minima', 'km/h'), ('punto_minima', 'm'),
                            ('punto_gas', 'm'), ('tiempo_curva', 's')]:
        valor = fila[columna]
        ref = mejor.get(columna, float('nan'))  # nan si no hay mejor
        # El tiempo con 3 decimales, que las diferencias son de centesimas
        formato = '%-16s %10.3f %10.3f %+10.3f  %s' if unidad == 's' else '%-16s %10.1f %10.1f %+10.1f  %s'
        print(formato % (columna, valor, ref, valor - ref, unidad))
    opciones = '  '.join('%s=%s' % (k, v) for k, v in ETIQUETAS.items())
    print(opciones + '  s=saltar  q=salir')


def dibujar(fila, mejor, g_fila, g_mejor):
    # Curva de esta vuelta (azul) frente a la mejor valida (gris)
    # g_fila y g_mejor: telemetria de la vuelta de cada una
    # Siempre la misma ventana: se borra y se vuelve a pintar
    plt.rcParams['figure.figsize'] = (9, 9)
    figura = plt.figure(1)
    figura.clf()
    ejes = figura.subplots(len(GRAFICAS), 1, sharex=True)

    a_dibujar = []
    if mejor is not None:
        a_dibujar.append((mejor, g_mejor, 'gray', 'mejor valida'))
    a_dibujar.append((fila, g_fila, 'tab:blue', 'esta'))

    for eje, (columna, titulo) in zip(ejes, GRAFICAS):
        eje.axvspan(fila['inicio'], fila['fin'], color='gold', alpha=0.2)
        for datos, g, color, texto in a_dibujar:
            d = g['distancia_vuelta']
            g = g[(d >= fila['ventana_a']) & (d <= fila['ventana_b'])]
            eje.plot(g['distancia_vuelta'], g[columna], color=color, label=texto)
            # Punto de frenada (rayas) y de gas a fondo (puntos), si los hay
            if pd.notna(datos['punto_frenada']):
                eje.axvline(datos['punto_frenada'], color=color, linestyle='--', linewidth=1)
            if pd.notna(datos['punto_gas']):
                eje.axvline(datos['punto_gas'], color=color, linestyle=':', linewidth=1)
        eje.set_ylabel(titulo)

    ejes[0].set_title('Vuelta %d - %s%s' % (fila['vuelta'], fila['nombre'],
                                           '  (INVALIDA)' if fila['curva_invalida'] else ''))
    ejes[0].legend(loc='best', fontsize=8)
    ejes[-1].set_xlabel('metros de vuelta   (-- frenada, : gas a fondo, amarillo = curva)')
    figura.tight_layout()
    plt.pause(0.1)  # deja que la ventana se pinte antes del input()
    return figura


def etiquetar(ruta_tabla, leer=input, graficas=False, n_ciegas=N_CIEGAS, repetir_otro=False):
    # leer: funcion que pide texto al usuario (en el test se cambia por una falsa)
    tabla = pd.read_csv(ruta_tabla)
    salida = ruta_etiquetas(ruta_tabla)
    if repetir_otro:
        if not os.path.exists(salida):
            print('No hay etiquetas que repetir')
            return
        a_repetir = elegir_repetidas(salida)
        salida = os.path.join(os.path.dirname(salida),
                              os.path.basename(salida).replace('etiquetas_', 'repetidas_', 1))
    if tabla.duplicated(['vuelta', 'nombre']).any():
        print('Hay curvas con el mismo nombre en una vuelta: revisa circuitos.py')
        return
    hechas = cargar_hechas(salida)

    # Mejor curva: de todas las sesiones si hay circuito, si no de esta
    carpeta = os.path.dirname(ruta_tabla)
    fichero_sesion = os.path.basename(ruta_tabla).replace('curvas_', '', 1)
    circuito = circuitos.circuito_de(ruta_tabla)
    if circuito is not None:
        ruta_ref = referencia.ruta_referencia(carpeta, circuito)
        if not os.path.exists(ruta_ref):
            print('Falta la referencia. Ejecuta antes: python referencia.py', circuito)
            return
        mejores = mejores_por_curva(pd.read_csv(ruta_ref))
    else:
        mejores = mejores_por_curva(tabla)

    filas = {(f['vuelta'], f['nombre']): f for _, f in tabla.iterrows()}
    if repetir_otro:
        # Solo las que hay que repetir, todas a ciegas
        ciegas = a_repetir
        orden = a_repetir
    else:
        # Primero las curvas a ciegas y luego el resto en orden
        ciegas = elegir_ciegas(tabla, n_ciegas)
        orden = ciegas + [clave for clave in filas if clave not in ciegas]
    pendientes = [clave for clave in orden if clave not in hechas]
    print('Curvas pendientes:', len(pendientes), 'de', len(orden))
    print('A ciegas pendientes:', len([c for c in ciegas if c not in hechas]), 'de', len(ciegas))

    if graficas:
        # Telemetria de esta sesion y de las sesiones de donde salen las mejores
        sesiones = {fichero_sesion: cargar_vueltas(carpeta, fichero_sesion)}
        for mejor in mejores.values():
            f = mejor.get('fichero', fichero_sesion)
            if f not in sesiones:
                sesiones[f] = cargar_vueltas(carpeta, f)
        plt.rcParams['figure.raise_window'] = False  # no quitar el foco a la consola
        plt.ion()

    nuevo = not os.path.exists(salida)
    with open(salida, 'a', newline='') as fichero:
        escritor = csv.writer(fichero)
        if nuevo:
            escritor.writerow(COLUMNAS_ETIQUETAS)
        for clave in pendientes:
            fila = filas[clave]
            a_ciegas = clave in ciegas
            mejor = mejores.get(fila['nombre'])
            mostrar(fila, mejor)
            if graficas:
                g_fila = sesiones[fichero_sesion][fila['vuelta']]
                g_mejor = None
                if mejor is not None:
                    g_mejor = sesiones[mejor.get('fichero', fichero_sesion)][mejor['vuelta']]
                dibujar(fila, mejor, g_fila, g_mejor)

            propuesta, motivo = proponer(fila, mejor)
            if a_ciegas:
                print('A CIEGAS: elige un numero')
            elif propuesta == 'otro':
                print('PROPUESTA: otro (%s). Elige un numero' % motivo)
            else:
                print('PROPUESTA: %s (%s). Enter = aceptar' % (propuesta, motivo))

            etiqueta = pedir_etiqueta(propuesta, a_ciegas, leer)
            if etiqueta == 'q':
                print('Guardado en', salida)
                return
            if etiqueta == 's':
                continue
            escritor.writerow([int(fila['vuelta']), int(fila['curva']), fila['nombre'],
                               propuesta, etiqueta, int(a_ciegas)])
            fichero.flush()
    print('Terminado. Guardado en', salida)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('tabla', help='curvas_sesion_XXX.csv')
    parser.add_argument('--sin-graficas', action='store_true',
                        help='solo numeros por consola')
    parser.add_argument('--repetir-otro', action='store_true',
                        help='repetir a ciegas las que se vieron con propuesta otro')
    args = parser.parse_args()
    etiquetar(args.tabla, graficas=not args.sin_graficas, repetir_otro=args.repetir_otro)


if __name__ == '__main__':
    main()
