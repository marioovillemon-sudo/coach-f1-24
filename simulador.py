# Simulador de paquetes UDP de F1 24 para probar el grabador sin el juego
# Pista inventada: rectangulo con 4 curvas a izquierdas
# (2 lentas de radio 30 m y 2 rapidas de radio 90 m)
# La meta esta en mitad de una recta para que ninguna curva quede partida
#
# Uso:
#   python simulador.py                    (1 vuelta limpia a tiempo real, 60 Hz)
#   python simulador.py --vueltas 20 --errores --plan plan.csv --rapido

import argparse
import csv
import math
import random
import socket
import time

import formato_f1_24 as f1

IP = '127.0.0.1'
PUERTO = 20777
HZ = 60
DT = 1.0 / HZ

# Tramos de la pista: (longitud en m, radio en m o 0 si es recta)
# Con estos valores el rectangulo cierra
R_LENTA = 30.0
R_RAPIDA = 90.0
TRAMOS = [
    (300.0, 0),
    (math.pi / 2 * R_LENTA, R_LENTA),
    (250.0, 0),
    (math.pi / 2 * R_RAPIDA, R_RAPIDA),
    (600.0, 0),
    (math.pi / 2 * R_LENTA, R_LENTA),
    (250.0, 0),
    (math.pi / 2 * R_RAPIDA, R_RAPIDA),
    (300.0, 0),
]
LONGITUD = sum(t[0] for t in TRAMOS)

V_MAX = 90.0        # m/s en recta (~324 km/h)
ACELERACION = 9.0   # m/s2 con acelerador a fondo
FRENADA = 40.0      # m/s2 con freno a fondo
G_CURVA = 3.5       # g lateral maxima en curva
G = 9.81

# Velocidad maxima (km/h) de cada marcha, de 1a a 8a
LIMITES_MARCHA = [80, 120, 160, 200, 240, 275, 305, 340]

# Errores que se pueden meter en una curva y su probabilidad
ERRORES = ['ninguno', 'frenar_tarde', 'frenar_pronto', 'gas_tarde', 'entrar_pasado']
PESOS = [0.4, 0.15, 0.15, 0.15, 0.15]

# Metros que se desplaza cada error
METROS_FRENAR_TARDE = 15
METROS_FRENAR_PRONTO = 40
METROS_GAS_TARDE = 40


def tramo_en(d):
    # Devuelve el radio del tramo en la distancia d (0 si es recta)
    acumulado = 0.0
    for largo, radio in TRAMOS:
        if d < acumulado + largo:
            return radio
        acumulado += largo
    return TRAMOS[-1][1]


def lista_curvas():
    # Devuelve [(inicio, fin, radio)] de cada curva de la pista
    curvas = []
    acumulado = 0.0
    for largo, radio in TRAMOS:
        if radio > 0:
            curvas.append((acumulado, acumulado + largo, radio))
        acumulado += largo
    return curvas


def crear_plan_errores(vueltas):
    # Para cada vuelta y curva: (error, factor de velocidad en curva)
    # Usa el random global, que ya tiene la semilla fijada en main()
    plan = []
    for _ in range(vueltas):
        fila = []
        for _ in lista_curvas():
            error = random.choices(ERRORES, PESOS)[0]
            factor = random.uniform(0.97, 1.03)  # cada vuelta es un poco distinta
            fila.append((error, factor))
        plan.append(fila)
    return plan


def crear_perfil_velocidad(errores_vuelta=None):
    # Velocidad objetivo por cada metro de pista
    # errores_vuelta: lista de (error, factor) por curva, o None para vuelta limpia
    n = int(LONGITUD) + 1
    perfil = [V_MAX] * n

    for k, (inicio, fin, radio) in enumerate(lista_curvas()):
        error, factor = 'ninguno', 1.0
        if errores_vuelta is not None:
            error, factor = errores_vuelta[k]
        v_curva = min(V_MAX, math.sqrt(G_CURVA * G * radio)) * factor
        ini, fn = inicio, fin

        if error == 'frenar_tarde':
            ini += METROS_FRENAR_TARDE   # sigue frenando dentro de la curva
            v_curva *= 0.85              # se pasa de frenada y pierde paso por curva
        elif error == 'frenar_pronto':
            ini -= METROS_FRENAR_PRONTO  # llega a la velocidad de curva antes
        elif error == 'gas_tarde':
            fn += METROS_GAS_TARDE       # tarda en volver a acelerar

        for m in range(max(0, int(ini)), min(n, int(fn) + 1)):
            v = v_curva
            if error == 'entrar_pasado':
                # entra rapido y tiene que levantar a mitad de curva
                if m < inicio + (fin - inicio) / 3:
                    v = v_curva * 1.12
                else:
                    v = v_curva * 0.88
            perfil[m] = min(perfil[m], v)

    # Pasada hacia atras para frenar antes de las curvas (dos veces porque la vuelta es circular)
    for _ in range(2):
        for m in range(n - 1, -1, -1):
            siguiente = perfil[(m + 1) % n]
            perfil[m] = min(perfil[m], math.sqrt(siguiente ** 2 + 2 * FRENADA * 1.0))
    return perfil


def crear_posiciones():
    # Posicion (x, z) por cada metro de pista, avanzando por los tramos
    posiciones = []
    x, z, rumbo = 0.0, 0.0, 0.0
    for m in range(int(LONGITUD) + 1):
        posiciones.append((x, z))
        radio = tramo_en(m)
        if radio > 0:
            rumbo += 1.0 / radio   # curvas a izquierdas
        x += math.cos(rumbo)
        z += math.sin(rumbo)
    return posiciones


def marcha_y_rpm(vel_kmh):
    marcha = 1
    while marcha < 8 and vel_kmh >= LIMITES_MARCHA[marcha - 1]:
        marcha += 1
    bajo = 0 if marcha == 1 else LIMITES_MARCHA[marcha - 2]
    alto = LIMITES_MARCHA[marcha - 1]
    fraccion = min(1.0, (vel_kmh - bajo) / (alto - bajo))
    return marcha, int(4000 + fraccion * 7500)


def cabecera(id_paquete, sesion, tiempo_sesion, frame):
    return f1.CABECERA.pack(f1.FORMATO_JUEGO, 24, 1, 0, 1, id_paquete,
                            sesion, tiempo_sesion, frame, frame, 0, 255)


def paquete_motion(sesion, t, frame, x, z, g_lat, g_lon):
    datos = cabecera(f1.ID_MOTION, sesion, t, frame)
    datos += f1.MOTION_COCHE.pack(x, 0.0, z, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                                  g_lat, g_lon, 1.0, 0, 0, 0)
    # Resto de coches a cero
    datos += bytes(f1.MOTION_COCHE.size * (f1.NUM_COCHES - 1))
    return datos


def paquete_lap(sesion, t, frame, vuelta, distancia, tiempo_vuelta, sector):
    datos = cabecera(f1.ID_LAP_DATA, sesion, t, frame)
    campos = [0] * 33
    campos[f1.LAP_TIEMPO_MS] = int(tiempo_vuelta * 1000)
    campos[10] = distancia          # lapDistance
    campos[11] = distancia + (vuelta - 1) * LONGITUD  # totalDistance
    campos[12] = 0.0                # safetyCarDelta
    campos[13] = 1                  # carPosition
    campos[f1.LAP_NUM_VUELTA] = vuelta
    campos[f1.LAP_SECTOR] = sector
    campos[f1.LAP_INVALIDA] = 0
    campos[31] = 0.0                # speedTrapFastestSpeed
    datos += f1.LAP_COCHE.pack(*campos)
    datos += bytes(f1.LAP_COCHE.size * (f1.NUM_COCHES - 1))
    datos += f1.LAP_EXTRA.pack(255, 255)
    return datos


def paquete_telemetria(sesion, t, frame, vel_kmh, acel, volante, freno, marcha, rpm, drs):
    datos = cabecera(f1.ID_CAR_TELEMETRY, sesion, t, frame)
    datos += f1.TELE_COCHE.pack(vel_kmh, acel, volante, freno, 0, marcha, rpm, drs,
                                0, 0, 500, 500, 500, 500, 90, 90, 90, 90,
                                100, 100, 100, 100, 105,
                                23.0, 23.0, 21.5, 21.5, 0, 0, 0, 0)
    datos += bytes(f1.TELE_COCHE.size * (f1.NUM_COCHES - 1))
    datos += f1.TELE_EXTRA.pack(255, 255, 0)
    return datos


def guardar_plan(plan, ruta):
    with open(ruta, 'w', newline='') as fichero:
        escritor = csv.writer(fichero)
        escritor.writerow(['vuelta', 'curva', 'error_simulado', 'factor_velocidad'])
        for i, fila in enumerate(plan):
            for k, (error, factor) in enumerate(fila):
                escritor.writerow([i + 1, k + 1, error, round(factor, 4)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vueltas', type=int, default=1)
    parser.add_argument('--errores', action='store_true',
                        help='meter errores aleatorios (con semilla fija) en las curvas')
    parser.add_argument('--plan', default=None,
                        help='CSV donde guardar que error se metio en cada curva')
    parser.add_argument('--rapido', action='store_true',
                        help='no esperar 1/60 s entre frames')
    args = parser.parse_args()

    random.seed(42)  # semilla fija para que el test sea reproducible
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sesion = random.getrandbits(63)
    posiciones = crear_posiciones()

    plan = None
    if args.errores:
        plan = crear_plan_errores(args.vueltas)
        if args.plan:
            guardar_plan(plan, args.plan)

    v = crear_perfil_velocidad()[0]   # empezamos lanzados en la recta
    t = 0.0
    frame = 0
    print('Enviando', args.vueltas, 'vuelta(s) de', round(LONGITUD), 'm a', IP, PUERTO)

    for vuelta in range(1, args.vueltas + 1):
        if plan is None:
            perfil = crear_perfil_velocidad()
        else:
            perfil = crear_perfil_velocidad(plan[vuelta - 1])
        d = 0.0
        tiempo_vuelta = 0.0
        while d < LONGITUD:
            m = int(d)
            objetivo = perfil[m]

            # Piloto sencillo: acelera si va lento, frena si va rapido
            if v < objetivo - 0.5:
                acel, freno = 1.0, 0.0
                a = ACELERACION * (1 - v / (V_MAX + 10))
            elif v > objetivo + 0.5:
                acel, freno = 0.0, 1.0
                a = -FRENADA
            else:
                acel, freno = 0.6, 0.0
                a = 0.0
            v = max(5.0, min(V_MAX, v + a * DT))

            radio = tramo_en(d)
            if radio > 0:
                volante = -min(1.0, 15.0 / radio)   # negativo = izquierda
                g_lat = v ** 2 / radio / G
            else:
                volante = 0.0
                g_lat = 0.0
            g_lon = a / G

            vel_kmh = int(v * 3.6)
            marcha, rpm = marcha_y_rpm(vel_kmh)
            drs = 1 if (radio == 0 and acel == 1.0 and vel_kmh > 250) else 0
            sector = min(2, int(d / (LONGITUD / 3)))
            x, z = posiciones[m]

            sock.sendto(paquete_motion(sesion, t, frame, x, z, g_lat, g_lon), (IP, PUERTO))
            sock.sendto(paquete_lap(sesion, t, frame, vuelta, d, tiempo_vuelta, sector), (IP, PUERTO))
            sock.sendto(paquete_telemetria(sesion, t, frame, vel_kmh, acel, volante, freno,
                                           marcha, rpm, drs), (IP, PUERTO))

            d += v * DT
            t += DT
            tiempo_vuelta += DT
            frame += 1
            time.sleep(0.0005 if args.rapido else DT)

        print('Vuelta', vuelta, 'tiempo', round(tiempo_vuelta, 3), 's')

    sock.close()
    print('Frames enviados:', frame)


if __name__ == '__main__':
    main()
