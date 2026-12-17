# Test del paso 1 ampliado: plan de errores reproducible y datos de prueba correctos
# Uso: python -m unittest test_simulador.py

import glob
import os
import random
import unittest

import pandas as pd

import formato_f1_24 as f1
import simulador

CARPETA = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(CARPETA, 'datos_prueba')


def primer_frenado(perfil, desde, hasta):
    # Primer metro (entre desde y hasta) donde la velocidad objetivo empieza a bajar
    for m in range(desde, hasta):
        if perfil[m + 1] < perfil[m] - 0.01:
            return m
    return None


class TestSimulador(unittest.TestCase):

    def test_plan_reproducible(self):
        random.seed(42)
        plan1 = simulador.crear_plan_errores(20)
        random.seed(42)
        plan2 = simulador.crear_plan_errores(20)
        self.assertEqual(plan1, plan2)
        # Salen todos los tipos de error
        tipos = set(error for fila in plan1 for error, _ in fila)
        self.assertEqual(tipos, set(simulador.ERRORES))

    def test_errores_cambian_el_perfil(self):
        inicio = int(simulador.lista_curvas()[0][0])
        limpio = simulador.crear_perfil_velocidad()
        sin_error = [('ninguno', 1.0)] * 4

        pronto = simulador.crear_perfil_velocidad([('frenar_pronto', 1.0)] + sin_error[1:])
        tarde = simulador.crear_perfil_velocidad([('frenar_tarde', 1.0)] + sin_error[1:])
        f_limpio = primer_frenado(limpio, 0, inicio + 50)
        self.assertLess(primer_frenado(pronto, 0, inicio + 50), f_limpio - 30)
        # Frenar tarde: llega a la entrada de la curva todavia rapido
        self.assertGreater(tarde[inicio], limpio[inicio] + 5)

    def test_datos_prueba(self):
        ficheros = glob.glob(os.path.join(DATOS, 'sesion_*.csv'))
        self.assertEqual(len(ficheros), 1, 'ejecuta antes generar_datos_prueba.py')
        df = pd.read_csv(ficheros[0])
        self.assertEqual(list(df.columns), f1.COLUMNAS)
        self.assertEqual(df['vuelta'].nunique(), 20)
        self.assertEqual(df.isna().sum().sum(), 0)
        # Sin frames perdidos
        self.assertEqual(df['frame'].diff().max(), 1)


if __name__ == '__main__':
    unittest.main()
