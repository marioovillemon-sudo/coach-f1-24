# Test del paso 4: datos, clasificacion, regresion y herramienta de prediccion
# Uso: python -m unittest test_modelos.py
# Necesita resultados/ (python clasificacion.py y python regresion.py)

import unittest

import pandas as pd

import clasificacion
import dataset
import regresion
from predecir import predecir_error


class TestModelos(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.datos = dataset.cargar()
        cls.train, cls.test = dataset.repartir(cls.datos)

    def test_dataset(self):
        self.assertEqual(self.datos[dataset.VARIABLES + ['d_tiempo', 'clase']].isna().sum().sum(), 0)
        self.assertFalse(self.datos.duplicated(['vuelta', 'nombre']).any())
        self.assertEqual(set(self.datos['clase']), set(clasificacion.CLASES))
        # El tiempo y la etiqueta no pueden estar entre las variables
        self.assertFalse({'d_tiempo', 'clase', 'regla'} & set(dataset.VARIABLES))

    def test_reparto(self):
        # Sin curvas repetidas entre train y test, y siempre el mismo reparto
        self.assertEqual(len(set(self.train.index) & set(self.test.index)), 0)
        _, otra_vez = dataset.repartir(self.datos)
        self.assertEqual(list(otra_vez.index), list(self.test.index))
        # Estratificado: proporciones parecidas
        dif = (self.train['clase'].value_counts(normalize=True)
               - self.test['clase'].value_counts(normalize=True)).abs()
        self.assertLess(dif.max(), 0.03)

    def test_accuracy_engana(self):
        # Decir siempre ok acierta un 80 % si el 80 % es ok, pero el F1 macro lo delata
        real = ['ok'] * 8 + ['frenar_tarde', 'gas_tarde']
        m = clasificacion.medir(real, ['ok'] * 10)
        self.assertEqual(m['accuracy'], 0.8)
        self.assertLess(m['f1_macro'], 0.2)

    def test_quitar_curvas_no_las_usa(self):
        # Si se quitan todas las de una clase, el modelo no puede predecirla
        arbol = clasificacion.modelos()['arbol'][0]
        quitar = self.datos['clase'] == 'otro'
        pred = clasificacion.predecir_quitando(arbol, dataset.VARIABLES, self.datos, quitar)
        self.assertNotIn('otro', set(pred))
        self.assertEqual(len(pred), len(self.datos))

    def test_regresion_mejor_que_la_media(self):
        train, test = self.train[~self.train['trompo']], self.test[~self.test['trompo']]
        metricas, _ = regresion.entrenar(train, test)
        mse = metricas.set_index('modelo')['mse_test']
        self.assertLess(mse['lineal'], mse['base_media'])

    def test_predecir_error(self):
        r = predecir_error(8, 'T1')
        self.assertIn(r['error'], clasificacion.CLASES)
        fila = self.datos[(self.datos['vuelta'] == 8) & (self.datos['nombre'] == 'T1')].iloc[0]
        self.assertAlmostEqual(r['tiempo_perdido'], fila['d_tiempo'], places=3)
        # Sin frenada, curva inexistente y curva sin gas a fondo
        self.assertIsNone(predecir_error(21, 'T7')['diferencias']['frenada_m'])
        self.assertIsNone(predecir_error(99, 'T1')['error'])
        self.assertIsNone(predecir_error(26, 'T9')['error'])


if __name__ == '__main__':
    unittest.main()
