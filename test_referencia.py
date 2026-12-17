# Test de la referencia con todas las sesiones (sesiones inventadas de Austria)
# Uso: python -m unittest test_referencia.py

import os
import tempfile
import unittest

import matplotlib
matplotlib.use('Agg')  # dibujar sin abrir ventana
import numpy as np
import pandas as pd

import curvas
import etiquetador
import referencia


def vuelta_falsa(num, velocidad, invalida=0, hasta=4323, rapida=None):
    # Una fila por metro a velocidad constante (m/s)
    # rapida: (desde, hasta) tramo donde va 10 m/s mas rapido
    d = np.arange(0, hasta)
    v = np.full(len(d), float(velocidad))
    if rapida is not None:
        v[(d >= rapida[0]) & (d <= rapida[1])] += 10
    return pd.DataFrame({
        'vuelta': num, 'frame': num * 10000 + d, 'distancia_vuelta': d,
        'tiempo': np.cumsum(1 / v), 'vuelta_invalida': invalida,
        'velocidad': v * 3.6, 'acelerador': 0.5, 'freno': 0.0, 'volante': 0.0})


class TestReferencia(unittest.TestCase):

    def test_mejor_de_todas_las_sesiones(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = os.path.join(tmp, 'austria')
            os.mkdir(carpeta)
            # Sesion 1: una vuelta normal
            s1 = vuelta_falsa(1, 60)
            # Sesion 2: mas lenta salvo en T3, y otra vuelta rapidisima pero invalida
            s2 = pd.concat([vuelta_falsa(1, 55, rapida=(1100, 1600)),
                            vuelta_falsa(2, 90, invalida=1)])
            # Sesion 3: media vuelta rapidisima, no cuenta porque no esta completa
            s3 = vuelta_falsa(1, 90, hasta=2500)
            for k, s in enumerate([s1, s2, s3]):
                s.to_csv(os.path.join(carpeta, 'sesion_%d.csv' % (k + 1)), index=False)

            mejores = referencia.calcular(carpeta, 'austria')
            origen = dict(zip(mejores['nombre'], mejores['fichero']))
            self.assertEqual(len(origen), 7)
            for nombre, fichero in origen.items():
                self.assertEqual(fichero, 'sesion_2.csv' if nombre == 'T3' else 'sesion_1.csv')

            # El etiquetador no deja empezar sin la referencia
            tabla, _ = curvas.tabla_curvas(s1, 'austria')
            ruta = os.path.join(carpeta, 'curvas_sesion_1.csv')
            tabla.to_csv(ruta, index=False)
            etiquetador.etiquetar(ruta, lambda texto: '0')
            self.assertFalse(os.path.exists(etiquetador.ruta_etiquetas(ruta)))

            # Con ella etiqueta las 7, dibujando tambien la T3 de la otra sesion
            mejores.to_csv(referencia.ruta_referencia(carpeta, 'austria'), index=False)
            etiquetador.etiquetar(ruta, lambda texto: '0', graficas=True)
            self.assertEqual(len(pd.read_csv(etiquetador.ruta_etiquetas(ruta))), 7)


if __name__ == '__main__':
    unittest.main()
