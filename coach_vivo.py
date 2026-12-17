# Paso 7: coach en vivo por voz
# Al acabar cada curva: clasificador + frase corta (sin LLM, para que sea inmediato)
# Al cruzar meta: el agente resume la vuelta en segundo plano y se lee en una recta
#
# Uso: python coach_vivo.py                    (escucha al juego y tambien graba la sesion)
#      python coach_vivo.py --sin-agente       (sin LLM: el resumen sale directo de la tabla)
#      python coach_vivo.py --repetir sesiones/austria/sesion_XXX.csv --vueltas 8 9
#                                              (sin el juego: repite vueltas grabadas)
# No usar a la vez que grabador.py: los dos escuchan el mismo puerto

import argparse
import csv
import os
import queue
import socket
import tempfile
import threading
import time

import joblib
import ollama
import pandas as pd

import agente
import circuitos
import curvas
import dataset
import formato_f1_24 as f1
import grabador

CIRCUITO = 'austria'
CADUCA = 4              # segundos: una frase de curva mas vieja ya no sirve
# El resumen se lee al salir de T1 o T3, porque despues hay recta
# Nada mas cruzar meta no: tapaba la frenada de T1
HUECOS = ['T1', 'T3']
FRASES = {'ok': 'bien', 'frenar_tarde': 'frenaste tarde',
          'frenar_pronto': 'frenaste pronto', 'gas_tarde': 'gas tarde'}


# ---------- Voz ----------

class Voz:
    # Habla en un hilo aparte para no parar la telemetria
    def __init__(self):
        self.cola = queue.Queue()
        threading.Thread(target=self.hablar, daemon=True).start()

    def decir(self, texto, caduca=None):
        self.cola.put((texto, time.time(), caduca))

    def hablar(self):
        import pyttsx3
        while True:
            texto, hora, caduca = self.cola.get()
            if caduca is None or time.time() - hora <= caduca:
                try:
                    # Motor nuevo en cada frase: si se reutiliza, solo suena la primera
                    motor = pyttsx3.init()
                    for v in motor.getProperty('voices'):
                        if 'ES-ES' in v.id.upper():
                            motor.setProperty('voice', v.id)
                    motor.setProperty('rate', 220)
                    motor.say(texto)
                    motor.runAndWait()
                    motor.stop()
                    del motor
                except Exception as e:
                    print('Fallo de voz:', e)
            self.cola.task_done()


def decir_tiempo(segundos):
    # 0.31 -> '3 décimas', 1.24 -> '1,2 segundos'. Con tildes porque se lee en voz alta
    if segundos >= 0.95:
        return ('%.1f segundos' % segundos).replace('.', ',')
    decimas = round(segundos * 10)
    if decimas < 1:
        return 'algo de tiempo'
    return '1 décima' if decimas == 1 else '%d décimas' % decimas


def frase(nombre, error, perdido):
    # 'otro' no dice la causa: solo se dice el tiempo
    # Tampoco se dice 'bien' si se ha perdido 1 decima o mas: ahi el clasificador falla
    if error == 'otro' or (error == 'ok' and perdido >= 0.1):
        return '%s, perdiste %s' % (nombre, decir_tiempo(perdido))
    return '%s, %s' % (nombre, FRASES[error])


# ---------- Coach ----------

class Coach:
    # Recibe la telemetria fila a fila con nueva_fila()
    def __init__(self, decir, carpeta, con_agente=True):
        self.decir = decir
        self.carpeta = carpeta          # donde guarda la tabla de curvas de hoy
        self.con_agente = con_agente
        datos = circuitos.CIRCUITOS[CIRCUITO]
        self.longitud = datos['longitud']
        self.curvas = datos['curvas']
        self.limites = dict(zip(self.curvas, curvas.ventanas(list(self.curvas.values()), self.longitud)))
        self.ref = pd.read_csv(agente.REFERENCIA).set_index('nombre')
        self.modelo = joblib.load(os.path.join(dataset.RESULTADOS, 'clasificador.joblib'))
        self.sesion = None
        self.vuelta = None
        self.filas = []                 # telemetria de la vuelta actual
        self.hechas = {}                # curvas ya analizadas de la vuelta actual
        self.hilo = None
        self.resumen = None             # resumen del agente que falta por leer

    def nueva_fila(self, fila):
        if fila['sesion'] != self.sesion:
            self.sesion = fila['sesion']
            self.vuelta = None
            self.resumen = None         # el de la sesion anterior ya no vale
        if fila['vuelta'] != self.vuelta:
            # Cruza meta (o es la primera fila que llega)
            if self.vuelta is not None and fila['vuelta'] == self.vuelta + 1:
                self.fin_de_vuelta()
            self.vuelta = fila['vuelta']
            self.filas = []
            self.hechas = {}
        d = fila['distancia_vuelta']
        if d < 0:
            return
        # Al reiniciar la vuelta el coche sale lanzado desde el metro 3193 con el
        # cronometro a 0: hasta que pase por meta no hay nada que medir
        if fila['tiempo'] == 0 and d > 50:
            self.filas = []
            self.hechas = {}
            return
        # Flashback: la distancia vuelve atras. Se borra lo que ya no vale
        if self.filas and d < self.filas[-1]['distancia_vuelta']:
            while self.filas and self.filas[-1]['distancia_vuelta'] > d:
                self.filas.pop()
            self.hechas = {n: c for n, c in self.hechas.items() if self.limites[n][1] <= d}
        self.filas.append(fila)

        for nombre, (a, b) in self.limites.items():
            if nombre not in self.hechas and d >= b:
                self.fin_de_curva(nombre, a, b)

    def fin_de_curva(self, nombre, a, b):
        self.hechas[nombre] = None
        if self.filas[0]['distancia_vuelta'] > a:
            return      # el programa empezo a mitad de vuelta
        # Las mismas funciones con las que se hizo la tabla del entrenamiento
        inicio, fin = self.curvas[nombre]
        metricas = curvas.analizar_curva(pd.DataFrame(self.filas), inicio, fin, a, b)
        if metricas is None:
            return
        numero = list(self.curvas).index(nombre) + 1
        self.hechas[nombre] = dict({'vuelta': self.vuelta, 'curva': numero, 'nombre': nombre}, **metricas,
                                   inicio=inicio, fin=fin, ventana_a=a, ventana_b=b)
        datos = dataset.calcular_diferencias(pd.DataFrame([self.hechas[nombre]]), self.ref)
        if datos['d_gas'].isna().any():
            print('V%d %s: sin gas a fondo, no se puede medir' % (self.vuelta, nombre))
        else:
            error = self.modelo['modelo'].predict(datos[self.modelo['columnas']])[0]
            perdido = float(datos['d_tiempo'].iloc[0])
            texto = frase(nombre, error, perdido)
            print('V%d %s: %s (%+.3f s)' % (self.vuelta, nombre, texto, perdido))
            self.decir(texto, CADUCA)
        if nombre in HUECOS and self.resumen:
            self.decir(self.resumen)
            self.resumen = None

    def fin_de_vuelta(self):
        # Solo vueltas con todas las curvas
        if len(self.hechas) < len(self.curvas) or None in self.hechas.values():
            print('V%d incompleta, sin resumen' % self.vuelta)
            return
        ruta = os.path.join(self.carpeta, 'curvas_sesion_%d.csv' % self.sesion)
        tabla = pd.DataFrame(self.hechas.values())
        if os.path.exists(ruta):
            vieja = pd.read_csv(ruta)
            tabla = pd.concat([vieja[vieja['vuelta'] != self.vuelta], tabla])
        tabla.to_csv(ruta, index=False)
        # Las herramientas del agente pasan a leer la sesion de hoy
        dataset.TABLA = agente.TABLA = ruta
        if not self.con_agente:
            self.resumen = self.resumen_fijo(self.vuelta)
            return
        if self.hilo and self.hilo.is_alive():
            return      # sigue con la vuelta anterior
        self.resumen = None
        self.hilo = threading.Thread(target=self.resumir, args=(self.vuelta,), daemon=True)
        self.hilo.start()

    def resumir(self, vuelta):
        try:
            r = agente.preguntar('Resume la vuelta %d' % vuelta)
            if r['problemas']:
                print('Agente con problemas:', r['problemas'])
                texto = self.resumen_fijo(vuelta)
            else:
                texto = r['respuesta']['resumen']
            print('Resumen V%d (%.1f s): %s' % (vuelta, r['segundos'], texto))
        except Exception as e:
            print('Fallo del agente:', e)
            texto = self.resumen_fijo(vuelta)
        self.resumen = texto

    def resumen_fijo(self, vuelta):
        # Si el agente falla o inventa datos se lee esto, que sale directo de la tabla
        tiempos = agente.historial(vuelta)['perdido_por_curva']
        curva = max(tiempos, key=tiempos.get)
        return 'Vuelta %d. Donde más pierdes es %s, %s' % (vuelta, curva, decir_tiempo(tiempos[curva]))


# ---------- De donde salen las filas ----------

def filas_del_juego(carpeta):
    # Igual que grabador.py: junta los paquetes, guarda el CSV y entrega cada fila
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    sock.bind((grabador.IP, grabador.PUERTO))
    sock.settimeout(0.5)    # para que Ctrl+C funcione aunque no llegue nada
    print('Escuchando al juego en', grabador.IP, grabador.PUERTO)
    sesion = motion = lap = fichero = None
    try:
        while True:
            try:
                datos, _ = sock.recvfrom(2048)
            except socket.timeout:
                continue
            if len(datos) < f1.CABECERA.size:
                continue
            cab = grabador.leer_cabecera(datos)
            if cab['formato'] != f1.FORMATO_JUEGO or cab['sesion'] == 0:
                continue
            if cab['sesion'] != sesion:
                if fichero:
                    fichero.close()
                sesion, motion, lap = cab['sesion'], None, None
                ruta = os.path.join(carpeta, 'sesion_%d.csv' % sesion)
                nuevo = not os.path.exists(ruta)
                fichero = open(ruta, 'a', newline='')
                escritor = csv.writer(fichero)
                if nuevo:
                    escritor.writerow(f1.COLUMNAS)
                print('Grabando sesion en', ruta)
            if cab['id'] == f1.ID_MOTION and len(datos) >= f1.TAM_MOTION:
                motion = grabador.leer_motion(datos, cab['jugador'])
            elif cab['id'] == f1.ID_LAP_DATA and len(datos) >= f1.TAM_LAP_DATA:
                lap = grabador.leer_lap_data(datos, cab['jugador'])
            elif cab['id'] == f1.ID_CAR_TELEMETRY and len(datos) >= f1.TAM_CAR_TELEMETRY:
                if motion is None or lap is None:
                    continue
                fila = dict(lap, sesion=sesion, frame=cab['frame'], **motion)
                fila.update(grabador.leer_telemetria(datos, cab['jugador']))
                escritor.writerow([fila[c] for c in f1.COLUMNAS])
                fichero.flush()
                yield fila
    finally:
        if fichero:
            fichero.close()
        sock.close()


def filas_grabadas(ruta, vueltas=None, pausas=True):
    # Repite una sesion grabada a la velocidad real
    df = pd.read_csv(ruta)
    if vueltas:
        df = df[df['vuelta'].isin(vueltas)]
    anterior = None
    reloj = time.time()
    for fila in df.to_dict('records'):
        if pausas and anterior:
            # El cronometro se pone a 0 en cada vuelta: ahi no se espera
            reloj += max(0, fila['tiempo'] - anterior['tiempo'])
            time.sleep(max(0, reloj - time.time()))
        anterior = fila
        yield fila


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--carpeta', default=os.path.join('sesiones', CIRCUITO))
    parser.add_argument('--sin-agente', action='store_true', help='sin LLM, por si la grafica no puede con el juego y llama3.1')
    parser.add_argument('--repetir', help='CSV de una sesion grabada, para probar sin el juego')
    parser.add_argument('--vueltas', type=int, nargs='+', help='vueltas que se repiten')
    args = parser.parse_args()

    voz = Voz()
    if args.repetir:
        # En una carpeta temporal, para no pisar la tabla de la sesion de verdad
        carpeta = tempfile.mkdtemp()
        filas = filas_grabadas(args.repetir, args.vueltas)
    else:
        carpeta = args.carpeta
        os.makedirs(carpeta, exist_ok=True)
        filas = filas_del_juego(carpeta)
    coach = Coach(voz.decir, carpeta, not args.sin_agente)

    if not args.sin_agente:
        # Se carga el modelo antes de salir a pista: la primera vez tarda unos segundos
        print('Cargando', agente.MODELO, '...')
        try:
            ollama.generate(model=agente.MODELO, prompt='', options={'num_ctx': 8192}, keep_alive='30m')
        except Exception as e:
            print('Ollama no responde, solo habra frases de curva y resumen fijo:', e)
    voz.decir('Coach preparado')
    try:
        for fila in filas:
            coach.nueva_fila(fila)
        # Fin de la repeticion: esperar a lo que falte por decir
        if coach.hilo:
            coach.hilo.join()
        if coach.resumen:
            voz.decir(coach.resumen)
        voz.cola.join()
    except KeyboardInterrupt:
        print('Parado por el usuario')


if __name__ == '__main__':
    main()
