# Test: lanza el grabador, manda una vuelta con el simulador y revisa el CSV
# Uso: python -m unittest test_grabador.py

import glob
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

import pandas as pd

import formato_f1_24 as f1
import simulador

CARPETA = os.path.dirname(os.path.abspath(__file__))


class TestGrabador(unittest.TestCase):

    def test_csv_completo(self):
        with tempfile.TemporaryDirectory() as tmp:
            grabador = subprocess.Popen(
                [sys.executable, os.path.join(CARPETA, 'grabador.py'),
                 '--segundos', '3', '--carpeta', tmp])
            time.sleep(1)  # dar tiempo a que abra el socket

            # Paquetes del menu (sesion 0): el grabador los debe ignorar
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            destino = (simulador.IP, simulador.PUERTO)
            sock.sendto(simulador.paquete_motion(0, 0.0, 0, 0.0, 0.0, 0.0, 0.0), destino)
            sock.sendto(simulador.paquete_lap(0, 0.0, 0, 1, 0.0, 0.0, 0), destino)
            sock.sendto(simulador.paquete_telemetria(0, 0.0, 0, 0, 0.0, 0.0, 0.0, 0, 4000, 0), destino)
            sock.close()

            subprocess.run(
                [sys.executable, os.path.join(CARPETA, 'simulador.py'), '--rapido'],
                check=True)

            grabador.wait(timeout=30)

            ficheros = glob.glob(os.path.join(tmp, '*.csv'))
            self.assertEqual(len(ficheros), 1)

            df = pd.read_csv(ficheros[0])
            self.assertEqual(list(df.columns), f1.COLUMNAS)
            self.assertGreater(len(df), 100)
            self.assertEqual(df.isna().sum().sum(), 0)

            # Comprobaciones basicas de valores
            self.assertTrue(df['frame'].is_monotonic_increasing)
            self.assertGreater(df['velocidad'].max(), 250)
            self.assertGreater(df['freno'].max(), 0.9)


if __name__ == '__main__':
    unittest.main()
