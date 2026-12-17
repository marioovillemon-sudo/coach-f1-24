# Genera los datos de prueba: 20 vueltas con errores, grabadas con el grabador real
# Uso: python generar_datos_prueba.py

import glob
import os
import subprocess
import sys
import time

CARPETA = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(CARPETA, 'datos_prueba')
VUELTAS = 20


def main():
    os.makedirs(DATOS, exist_ok=True)
    # Borrar grabaciones anteriores (el grabador anade si el fichero existe)
    antiguos = glob.glob(os.path.join(DATOS, 'sesion_*.csv')) + glob.glob(os.path.join(DATOS, 'curvas_*.csv'))
    for ruta in antiguos:
        os.remove(ruta)

    grabador = subprocess.Popen(
        [sys.executable, os.path.join(CARPETA, 'grabador.py'),
         '--segundos', '3', '--carpeta', DATOS])
    time.sleep(1)  # dar tiempo a que abra el socket

    subprocess.run(
        [sys.executable, os.path.join(CARPETA, 'simulador.py'),
         '--vueltas', str(VUELTAS), '--errores', '--rapido',
         '--plan', os.path.join(DATOS, 'errores_simulados.csv')],
        check=True)

    grabador.wait(timeout=60)
    print('Datos de prueba en', DATOS)


if __name__ == '__main__':
    main()
