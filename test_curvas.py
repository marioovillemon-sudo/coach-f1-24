# Test del paso 2: detector de curvas y tabla por vuelta
# Uso: python -m unittest test_curvas.py
# Necesita datos_prueba/ (python generar_datos_prueba.py)

import glob
import os
import unittest

import numpy as np
import pandas as pd

import circuitos
import curvas
import simulador

CARPETA = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(CARPETA, 'datos_prueba')


def curva_falsa(puntos_gas, puntos_vel):
    # Vuelta inventada con un punto por metro; gas y velocidad se dan
    # como listas de (metro, valor) y se interpolan entre medias
    d = np.arange(2850, 3236)
    return pd.DataFrame({
        'distancia_vuelta': d, 'tiempo': (d - 2850) / 60.0,
        'acelerador': np.interp(d, *zip(*puntos_gas)),
        'velocidad': np.interp(d, *zip(*puntos_vel)),
        'freno': 0.0, 'vuelta_invalida': 0})


class TestCurvas(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        ruta = glob.glob(os.path.join(DATOS, 'sesion_*.csv'))[0]
        cls.datos = pd.read_csv(ruta)
        cls.tabla, cls.curvas = curvas.tabla_curvas(cls.datos)
        plan = pd.read_csv(os.path.join(DATOS, 'errores_simulados.csv'))
        cls.junto = cls.tabla.merge(plan, on=['vuelta', 'curva'])

    def test_detecta_las_4_curvas(self):
        reales = simulador.lista_curvas()
        self.assertEqual(len(self.curvas), len(reales))
        for (ini, fin), (ini_real, fin_real, _) in zip(self.curvas, reales):
            self.assertLess(abs(ini - ini_real), 10)
            self.assertLess(abs(fin - fin_real), 10)

    def test_tabla_completa(self):
        self.assertEqual(len(self.tabla), 20 * 4)
        columnas = ['vel_entrada', 'vel_minima', 'punto_gas', 'tiempo_curva']
        self.assertEqual(self.tabla[columnas].isna().sum().sum(), 0)
        # Los metros guardados son los de las curvas detectadas
        vuelta1 = self.tabla[self.tabla['vuelta'] == 1]
        self.assertEqual(vuelta1[['inicio', 'fin']].values.tolist(), [list(c) for c in self.curvas])
        self.assertTrue((self.tabla['ventana_a'] < self.tabla['inicio']).all())
        self.assertTrue((self.tabla['ventana_b'] > self.tabla['fin']).all())

    def media(self, curva, error, columna):
        filas = self.junto[(self.junto['curva'] == curva) & (self.junto['error_simulado'] == error)]
        return filas[columna].mean()

    def test_metricas_reflejan_los_errores(self):
        # Curvas lentas (1 y 3), donde siempre hay frenada
        for c in [1, 3]:
            base_frenada = self.media(c, 'ninguno', 'punto_frenada')
            self.assertLess(self.media(c, 'frenar_pronto', 'punto_frenada'), base_frenada - 20)
            self.assertGreater(self.media(c, 'frenar_tarde', 'punto_frenada'), base_frenada + 5)
            self.assertGreater(self.media(c, 'gas_tarde', 'punto_gas'),
                               self.media(c, 'ninguno', 'punto_gas') + 20)
            self.assertGreater(self.media(c, 'entrar_pasado', 'vel_entrada'),
                               self.media(c, 'ninguno', 'vel_entrada') + 5)

    def test_flashback(self):
        # La distancia vuelve de 300 a 100: se queda solo el segundo intento
        filas = []
        frame = 0
        for d in list(range(0, 301, 10)) + list(range(100, 1001, 10)):
            filas.append({'vuelta': 1, 'frame': frame, 'distancia_vuelta': d,
                          'tiempo': frame / 10, 'volante': 0.0})
            frame += 1
        vueltas, _ = curvas.limpiar_vueltas(pd.DataFrame(filas))
        d = vueltas[1]['distancia_vuelta']
        self.assertTrue(d.is_monotonic_increasing)
        self.assertEqual(d.tolist().count(200), 1)

    def test_curva_invalida(self):
        # Infraccion en la vuelta 2, 20 m despues de acabar la curva 2:
        # cae en su ventana, asi que son invalidas la 2, la 3 y la 4, pero no la 1
        df = self.datos.copy()
        metro = self.curvas[1][1] + 20
        df.loc[(df['vuelta'] == 2) & (df['distancia_vuelta'] >= metro), 'vuelta_invalida'] = 1
        tabla, _ = curvas.tabla_curvas(df)
        vuelta2 = tabla[tabla['vuelta'] == 2]
        self.assertEqual(vuelta2['curva_invalida'].tolist(), [0, 1, 1, 1])
        # El resto de vueltas sigue siendo valido
        self.assertEqual(tabla[tabla['vuelta'] != 2]['curva_invalida'].sum(), 0)

    def test_circuito_por_carpeta(self):
        self.assertEqual(circuitos.circuito_de('sesiones/austria/sesion_1.csv'), 'austria')
        self.assertIsNone(circuitos.circuito_de('datos_prueba/sesion_1.csv'))

    def test_gas_antes_de_la_minima(self):
        # Caso T7 real: gas a fondo en 3053 pero velocidad minima en 3093
        g = curva_falsa([(2962, 1), (2965, 0), (3003, 0), (3052, 0.8), (3053, 1)],
                        [(2960, 257), (3093, 190), (3235, 243)])
        m = curvas.analizar_curva(g, 2975, 3135, 2850, 3235)
        self.assertEqual(m['punto_minima'], 3093)
        self.assertEqual(m['punto_gas'], 3053)

    def test_gas_con_dos_levantadas(self):
        # Levanta a 0, vuelve a fondo en 3021 y levanta otra vez a 0:
        # el gas bueno es el de despues de la segunda levantada (3081)
        g = curva_falsa([(2962, 1), (2965, 0), (3020, 0), (3021, 1), (3040, 1),
                         (3041, 0), (3080, 0), (3081, 1)],
                        [(2960, 257), (3015, 190), (3235, 243)])
        m = curvas.analizar_curva(g, 2975, 3135, 2850, 3235)
        self.assertEqual(m['punto_gas'], 3081)

    def frenada_falsa(self, frenadas):
        # Curva de 2975 a 3135, ventana de 2850 a 3235; frenadas = [(desde, hasta)]
        g = curva_falsa([(2850, 0.5), (3235, 0.5)], [(2850, 250), (3050, 180), (3235, 240)])
        for desde, hasta in frenadas:
            g.loc[g['distancia_vuelta'].between(desde, hasta), 'freno'] = 1.0
        return curvas.analizar_curva(g, 2975, 3135, 2850, 3235)['punto_frenada']

    def test_frenada_de_la_curva_siguiente(self):
        # Como T9 en la vuelta 18: solo frena despues del final, para la siguiente
        self.assertTrue(np.isnan(self.frenada_falsa([(3200, 3235)])))

    def test_frenada_de_la_curva_anterior(self):
        # Como T10 en la vuelta 11: la ventana empieza con el freno ya pisado
        self.assertEqual(self.frenada_falsa([(2850, 2853), (2940, 2970)]), 2940)
        self.assertTrue(np.isnan(self.frenada_falsa([(2850, 2853)])))


if __name__ == '__main__':
    unittest.main()
