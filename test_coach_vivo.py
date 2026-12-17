# Tests del coach en vivo, sin juego, sin voz y sin Ollama
# Usa la sesion real grabada: en vivo tiene que salir lo mismo que en la tabla
# Uso: python -m unittest test_coach_vivo.py

import os
import tempfile
import unittest
from unittest import mock

import pandas as pd

import agente
import coach_vivo
import dataset
from predecir import predecir_error

SESION = os.path.join(dataset.CARPETA, dataset.SESION)


class TestFrases(unittest.TestCase):
    def test_frases(self):
        self.assertEqual(coach_vivo.frase('T7', 'frenar_tarde', 0.2), 'T7, frenaste tarde')
        self.assertEqual(coach_vivo.frase('T1', 'ok', 0.01), 'T1, bien')
        self.assertEqual(coach_vivo.frase('T3', 'ok', 0.22), 'T3, perdiste 2 décimas')
        self.assertEqual(coach_vivo.frase('T3', 'otro', 0.31), 'T3, perdiste 3 décimas')
        self.assertEqual(coach_vivo.frase('T3', 'otro', 0.02), 'T3, perdiste algo de tiempo')
        self.assertEqual(coach_vivo.frase('T4', 'otro', 7.704), 'T4, perdiste 7,7 segundos')


@unittest.skipUnless(os.path.exists(SESION), 'SALTADO: falta la sesion grabada')
class TestCoach(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dichas = []
        self.tablas = dataset.TABLA, agente.TABLA

    def tearDown(self):
        dataset.TABLA, agente.TABLA = self.tablas
        self.tmp.cleanup()

    def crear(self, con_agente=False):
        return coach_vivo.Coach(lambda texto, caduca=None: self.dichas.append(texto),
                                self.tmp.name, con_agente)

    def test_igual_que_la_tabla(self):
        # Todas las curvas de la sesion: mismas medidas y misma prediccion que predecir.py
        coach = self.crear()
        for fila in coach_vivo.filas_grabadas(SESION, pausas=False):
            coach.nueva_fila(fila)
        real = pd.read_csv(self.tablas[0]).set_index(['vuelta', 'nombre'])
        vivo = pd.read_csv(os.path.join(self.tmp.name, 'curvas_' + dataset.SESION))
        vivo = vivo.set_index(['vuelta', 'nombre'])
        self.assertGreaterEqual(len(vivo), 160)
        pd.testing.assert_frame_equal(vivo, real.loc[vivo.index, vivo.columns], check_dtype=False)

        # predecir_error vuelve a leer la tabla de verdad
        dataset.TABLA, agente.TABLA = self.tablas
        self.dichas.clear()
        coach = self.crear()
        for fila in coach_vivo.filas_grabadas(SESION, [8], pausas=False):
            coach.nueva_fila(fila)
        esperadas = []
        for curva in coach.curvas:
            p = predecir_error(8, curva)
            esperadas.append(coach_vivo.frase(curva, p['error'], p['tiempo_perdido']))
        self.assertEqual(self.dichas, esperadas)

    def test_empezar_a_mitad_de_vuelta(self):
        coach = self.crear()
        for fila in coach_vivo.filas_grabadas(SESION, [8], pausas=False):
            if fila['distancia_vuelta'] > 2000:
                coach.nueva_fila(fila)
        self.assertEqual([t.split(',')[0] for t in self.dichas], ['T6', 'T7', 'T9', 'T10'])

    def test_reinicio_de_vuelta(self):
        # La vuelta 21 se reinicio dos veces: no se dice nada de la vuelta lanzada
        coach = self.crear()
        for fila in coach_vivo.filas_grabadas(SESION, [21], pausas=False):
            coach.nueva_fila(fila)
        self.assertEqual([t.split(',')[0] for t in self.dichas],
                         ['T1', 'T3', 'T4', 'T6', 'T7', 'T9'] + ['T1'] + list(coach.curvas))

    def test_flashback(self):
        # Pasa T1, vuelve atras y la repite: T1 se analiza otra vez
        filas = list(coach_vivo.filas_grabadas(SESION, [8], pausas=False))
        coach = self.crear()
        for fila in [f for f in filas if f['distancia_vuelta'] < 700]:
            coach.nueva_fila(fila)
        for fila in [f for f in filas if 300 < f['distancia_vuelta'] < 1700]:
            coach.nueva_fila(fila)
        self.assertEqual([t.split(',')[0] for t in self.dichas], ['T1', 'T1', 'T3'])
        self.assertEqual(self.dichas[0], self.dichas[1])

    def test_resumen_sin_agente(self):
        coach = self.crear()
        for fila in coach_vivo.filas_grabadas(SESION, [8, 9], pausas=False):
            coach.nueva_fila(fila)
        self.assertEqual(self.dichas[8], 'Vuelta 8. Donde más pierdes es T3, 2 décimas')

    def probar_resumen(self, respuesta):
        coach = self.crear(con_agente=True)
        with mock.patch('agente.preguntar', return_value=respuesta) as llm:
            for fila in coach_vivo.filas_grabadas(SESION, [8, 9], pausas=False):
                coach.nueva_fila(fila)
                if coach.hilo:
                    coach.hilo.join()
            llm.assert_called_once_with('Resume la vuelta 8')
        # El resumen va justo despues de la frase de T1 de la vuelta siguiente
        self.assertTrue(self.dichas[7].startswith('T1, '))
        return self.dichas[8]

    def test_resumen_al_cruzar_meta(self):
        r = {'respuesta': {'resumen': 'Pierdes en T3.'}, 'problemas': [], 'segundos': 1}
        self.assertEqual(self.probar_resumen(r), 'Pierdes en T3.')

    def test_resumen_con_datos_inventados_no_se_lee(self):
        r = {'respuesta': {'resumen': 'Perdiste 5 segundos.'}, 'problemas': ['numero'], 'segundos': 1}
        self.assertEqual(self.probar_resumen(r), 'Vuelta 8. Donde más pierdes es T3, 2 décimas')


if __name__ == '__main__':
    unittest.main()
