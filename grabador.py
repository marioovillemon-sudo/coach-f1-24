# Grabador de telemetria UDP de F1 24
# Escucha en 127.0.0.1:20777 y guarda un CSV por sesion
#
# Uso:
#   python grabador.py                 (graba hasta Ctrl+C)
#   python grabador.py --segundos 5    (para tras 5 s sin recibir paquetes)

import argparse
import csv
import os
import socket
import time

import formato_f1_24 as f1

IP = '127.0.0.1'
PUERTO = 20777


def leer_cabecera(datos):
    campos = f1.CABECERA.unpack_from(datos, 0)
    return {
        'formato': campos[0],
        'id': campos[5],
        'sesion': campos[6],
        'frame': campos[9],          # overallFrameIdentifier
        'jugador': campos[10],
    }


def leer_motion(datos, jugador):
    inicio = f1.CABECERA.size + jugador * f1.MOTION_COCHE.size
    c = f1.MOTION_COCHE.unpack_from(datos, inicio)
    return {
        'pos_x': c[0],
        'pos_z': c[2],
        'g_lateral': c[12],
        'g_longitudinal': c[13],
    }


def leer_lap_data(datos, jugador):
    inicio = f1.CABECERA.size + jugador * f1.LAP_COCHE.size
    c = f1.LAP_COCHE.unpack_from(datos, inicio)
    return {
        'vuelta': c[f1.LAP_NUM_VUELTA],
        'distancia_vuelta': c[f1.LAP_DISTANCIA],
        'tiempo': c[f1.LAP_TIEMPO_MS] / 1000.0,
        'sector': c[f1.LAP_SECTOR],
        'vuelta_invalida': c[f1.LAP_INVALIDA],
    }


def leer_telemetria(datos, jugador):
    inicio = f1.CABECERA.size + jugador * f1.TELE_COCHE.size
    c = f1.TELE_COCHE.unpack_from(datos, inicio)
    return {
        'velocidad': c[0],
        'acelerador': c[1],
        'volante': c[2],
        'freno': c[3],
        'marcha': c[5],
        'rpm': c[6],
        'drs': c[7],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--segundos', type=float, default=None,
                        help='parar tras N segundos sin paquetes')
    parser.add_argument('--carpeta', default='sesiones',
                        help='carpeta donde guardar los CSV')
    parser.add_argument('--ver', action='store_true',
                        help='imprimir una linea de datos cada 60 filas')
    args = parser.parse_args()

    os.makedirs(args.carpeta, exist_ok=True)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # Buffer grande para no perder paquetes si llegan muy seguidos
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    sock.bind((IP, PUERTO))
    sock.settimeout(0.5)
    print('Escuchando en', IP, PUERTO)

    # Ultimos datos recibidos de cada paquete
    ultimo_motion = None
    ultimo_lap = None

    sesion_actual = None
    fichero = None
    escritor = None
    filas = 0
    ultimo_paquete = time.time()

    try:
        while True:
            try:
                datos, _ = sock.recvfrom(2048)
            except socket.timeout:
                if args.segundos is not None and time.time() - ultimo_paquete > args.segundos:
                    print('Sin paquetes durante', args.segundos, 's, paro')
                    break
                continue

            ultimo_paquete = time.time()

            if len(datos) < f1.CABECERA.size:
                continue
            cab = leer_cabecera(datos)
            if cab['formato'] != f1.FORMATO_JUEGO:
                continue
            # Sesion 0 = menu del juego, no hay nada que grabar
            if cab['sesion'] == 0:
                continue

            # Sesion nueva: cerrar CSV anterior y abrir otro
            if cab['sesion'] != sesion_actual:
                if fichero is not None:
                    fichero.close()
                sesion_actual = cab['sesion']
                ruta = os.path.join(args.carpeta, 'sesion_%d.csv' % sesion_actual)
                nuevo = not os.path.exists(ruta)
                fichero = open(ruta, 'a', newline='')
                escritor = csv.writer(fichero)
                if nuevo:
                    escritor.writerow(f1.COLUMNAS)
                ultimo_motion = None
                ultimo_lap = None
                print('Grabando sesion en', ruta)

            jugador = cab['jugador']

            if cab['id'] == f1.ID_MOTION and len(datos) >= f1.TAM_MOTION:
                ultimo_motion = leer_motion(datos, jugador)

            elif cab['id'] == f1.ID_LAP_DATA and len(datos) >= f1.TAM_LAP_DATA:
                ultimo_lap = leer_lap_data(datos, jugador)

            elif cab['id'] == f1.ID_CAR_TELEMETRY and len(datos) >= f1.TAM_CAR_TELEMETRY:
                # La telemetria dispara la fila; sin motion o lap no escribimos
                if ultimo_motion is None or ultimo_lap is None:
                    continue
                fila = {'sesion': cab['sesion'], 'frame': cab['frame']}
                fila.update(ultimo_lap)
                fila.update(leer_telemetria(datos, jugador))
                fila.update(ultimo_motion)
                escritor.writerow([fila[col] for col in f1.COLUMNAS])
                fichero.flush()
                filas += 1

                # Datos en directo: una linea por segundo a 60 Hz
                if args.ver and filas % 60 == 0:
                    print('V %2d | d %7.1f m | %3d km/h | M %2d | %5d rpm | ac %.2f | fr %.2f | gl %5.2f' % (
                        fila['vuelta'], fila['distancia_vuelta'], fila['velocidad'],
                        fila['marcha'], fila['rpm'], fila['acelerador'],
                        fila['freno'], fila['g_lateral']))

    except KeyboardInterrupt:
        print('Parado por el usuario')
    finally:
        if fichero is not None:
            fichero.close()
        sock.close()
        print('Filas grabadas:', filas)


if __name__ == '__main__':
    main()
