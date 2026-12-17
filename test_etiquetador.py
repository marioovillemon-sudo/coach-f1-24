# Test del paso 3: etiquetador con respuestas falsas (no toca datos_prueba)
# Uso: python -m unittest test_etiquetador.py
# Necesita datos_prueba/ (python generar_datos_prueba.py)

import contextlib
import glob
import io
import os
import shutil
import tempfile
import unittest

import matplotlib
matplotlib.use('Agg')  # dibujar sin abrir ventana
import pandas as pd

import curvas
import etiquetador

CARPETA = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(CARPETA, 'datos_prueba')


def respuestas(lista):
    # Devuelve una funcion que imita a input() con respuestas fijas
    pila = list(lista)
    return lambda texto: pila.pop(0)


def tabla_falsa(nombres):
    # Tabla de una vuelta con las curvas indicadas
    n = len(nombres)
    return pd.DataFrame({
        'vuelta': [1] * n, 'curva': range(1, n + 1), 'nombre': nombres,
        'curva_invalida': [0] * n, 'punto_frenada': [230.0] * n,
        'vel_entrada': [120.0] * n, 'vel_minima': [115] * n, 'punto_minima': [300.0] * n,
        'punto_gas': [348.0] * n, 'tiempo_curva': [7.0] * n})


class TestEtiquetador(unittest.TestCase):

    def test_etiquetar_y_continuar(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, 'curvas_sesion_1.csv')
            pd.DataFrame({
                'vuelta': [1, 1, 2], 'curva': [1, 2, 1], 'nombre': ['T1', 'T3', 'T1'],
                'curva_invalida': [0, 1, 0],
                'punto_frenada': [230.0, 600.0, 210.0], 'vel_entrada': [120.0, 200.0, 118.0],
                'vel_minima': [115, 200, 116], 'punto_minima': [300.0, 650.0, 301.0],
                'punto_gas': [348.0, 714.0, 348.0], 'tiempo_curva': [7.0, 8.3, 7.6],
            }).to_csv(ruta, index=False)

            # 1a sesion: etiqueta la 1a, opcion no valida y salta la 2a, etiqueta la 3a
            etiquetador.etiquetar(ruta, respuestas(['1', 'x', 's', '2']), n_ciegas=0)
            salida = etiquetador.ruta_etiquetas(ruta)
            df = pd.read_csv(salida)
            self.assertEqual(list(df.columns), etiquetador.COLUMNAS_ETIQUETAS)
            self.assertEqual(df['etiqueta'].tolist(), ['frenar_tarde', 'frenar_pronto'])

            # 2a sesion: solo queda la saltada; salir sin etiquetar no anade nada
            etiquetador.etiquetar(ruta, respuestas(['q']))
            self.assertEqual(len(pd.read_csv(salida)), 2)

            # 3a sesion: etiqueta la que faltaba
            etiquetador.etiquetar(ruta, respuestas(['0']))
            df = pd.read_csv(salida)
            self.assertEqual(len(df), 3)
            self.assertEqual(df.iloc[2]['etiqueta'], 'ok')
            self.assertEqual((df.iloc[2]['vuelta'], df.iloc[2]['curva']), (1, 2))

    def test_empareja_por_nombre(self):
        # Se etiqueta T3 como curva 2. Luego se detecta una curva mas (T2)
        # y T3 pasa a ser la 3: su etiqueta tiene que seguir siendo de T3
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, 'curvas_sesion_1.csv')
            tabla_falsa(['T1', 'T3']).to_csv(ruta, index=False)
            etiquetador.etiquetar(ruta, respuestas(['0', '1']))

            tabla_falsa(['T1', 'T2', 'T3']).to_csv(ruta, index=False)
            # Solo debe preguntar por T2 (si preguntara mas, faltarian respuestas)
            etiquetador.etiquetar(ruta, respuestas(['3']))

            df = pd.read_csv(etiquetador.ruta_etiquetas(ruta))
            self.assertEqual(dict(zip(df['nombre'], df['etiqueta'])),
                             {'T1': 'ok', 'T3': 'frenar_tarde', 'T2': 'gas_tarde'})

    def test_nombres_repetidos(self):
        # Dos curvas con el mismo nombre no se pueden distinguir: no deja etiquetar
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, 'curvas_sesion_1.csv')
            tabla_falsa(['T6', 'T6']).to_csv(ruta, index=False)
            etiquetador.etiquetar(ruta, respuestas([]))
            self.assertFalse(os.path.exists(etiquetador.ruta_etiquetas(ruta)))

    def test_mejor_solo_validas(self):
        tabla = pd.DataFrame({'vuelta': [1, 2, 3, 1], 'nombre': ['T1', 'T1', 'T1', 'T3'],
                              'curva_invalida': [1, 0, 0, 1],
                              'tiempo_curva': [6.0, 6.5, 6.8, 7.0]})
        mejores = etiquetador.mejores_por_curva(tabla)
        self.assertEqual(mejores['T1']['vuelta'], 2)  # la 1 es mas rapida pero invalida
        self.assertNotIn('T3', mejores)               # sin ninguna valida no hay mejor

    def test_graficas(self):
        # Copia de los datos de prueba, para no escribir etiquetas en datos_prueba
        with tempfile.TemporaryDirectory() as tmp:
            sesion = glob.glob(os.path.join(DATOS, 'sesion_*.csv'))[0]
            shutil.copy(sesion, tmp)
            tabla, _ = curvas.tabla_curvas(pd.read_csv(sesion))
            ruta = os.path.join(tmp, 'curvas_' + os.path.basename(sesion))
            tabla.to_csv(ruta, index=False)

            vueltas = etiquetador.cargar_vueltas(tmp, os.path.basename(sesion))
            fila = tabla.iloc[0]
            mejor = etiquetador.mejores_por_curva(tabla)['C1']
            for ref, lineas in [(mejor, 2), (None, 1)]:
                g_ref = vueltas[ref['vuelta']] if ref is not None else None
                figura = etiquetador.dibujar(fila, ref, vueltas[fila['vuelta']], g_ref)
                self.assertEqual(len(figura.axes), 4)
                for eje in figura.axes:
                    # Las lineas de datos llevan nombre; las verticales no
                    con_nombre = eje.get_legend_handles_labels()[1]
                    self.assertEqual(len(con_nombre), lineas)

            # Recorrido completo con graficas: etiqueta una y sale
            etiquetador.etiquetar(ruta, respuestas(['0', 'q']), graficas=True)
            self.assertEqual(len(pd.read_csv(etiquetador.ruta_etiquetas(ruta))), 1)

    def test_propuesta_cada_regla(self):
        mejor = {'tiempo_curva': 7.0, 'punto_frenada': 300.0, 'vel_entrada': 200.0,
                 'vel_minima': 150, 'punto_gas': 400.0}
        # (tiempo, frenada, entrada, minima, gas) de diferencia con la mejor
        casos = [((0.04, 30, 0, 0, 0), 'ok'),
                 ((0.2, 12, 0, 0, 20), 'frenar_tarde'),     # tambien gas tarde: gana la causa
                 ((0.2, -4, -6, 0, 0), 'frenar_pronto'),
                 ((0.2, -4, -2, 0, 0), 'otro'),             # frena antes pero entra casi igual
                 ((0.2, 2, 12, -6, 0), 'entrar_pasado'),
                 ((0.2, 0, 0, 0, 16), 'gas_tarde'),
                 ((0.2, float('nan'), 0, 0, 0), 'otro')]    # sin frenada
        columnas = ['tiempo_curva', 'punto_frenada', 'vel_entrada', 'vel_minima', 'punto_gas']
        for difs, esperada in casos:
            fila = {c: mejor[c] + dif for c, dif in zip(columnas, difs)}
            self.assertEqual(etiquetador.proponer(fila, mejor)[0], esperada, difs)
        self.assertEqual(etiquetador.proponer(mejor, None)[0], 'otro')

    def test_enter_y_cambio(self):
        # Enter acepta, un numero cambia, y en 'otro' Enter no vale
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, 'curvas_sesion_1.csv')
            tabla = pd.concat([tabla_falsa(['T1', 'T3', 'T4']), tabla_falsa(['T1', 'T3', 'T4'])])
            tabla['vuelta'] = [1, 1, 1, 2, 2, 2]
            tabla['tiempo_curva'] = [7.0, 7.0, 7.0, 7.0, 7.5, 7.5]
            tabla['punto_frenada'] = [230.0, 230.0, 230.0, 230.0, 250.0, 230.0]
            tabla.to_csv(ruta, index=False)
            etiquetador.etiquetar(ruta, respuestas(['', '', '', '', '3', '', '5']), n_ciegas=0)
            df = pd.read_csv(etiquetador.ruta_etiquetas(ruta))
            self.assertEqual(df['propuesta'].tolist()[3:], ['ok', 'frenar_tarde', 'otro'])
            self.assertEqual(df['etiqueta'].tolist()[3:], ['ok', 'gas_tarde', 'otro'])
            self.assertEqual(df['a_ciegas'].sum(), 0)

    def test_a_ciegas(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, 'curvas_sesion_1.csv')
            tabla_falsa(['T1', 'T3', 'T4', 'T6']).to_csv(ruta, index=False)
            tabla = pd.read_csv(ruta)
            ciegas = etiquetador.elegir_ciegas(tabla, 2)
            self.assertEqual(ciegas, etiquetador.elegir_ciegas(tabla, 2))  # misma seed

            # Las 2 primeras a ciegas: Enter no vale y la propuesta no sale por pantalla
            pantalla = io.StringIO()
            with contextlib.redirect_stdout(pantalla):
                etiquetador.etiquetar(ruta, respuestas(['', '1', '1', 'q']), n_ciegas=2)
            self.assertEqual(pantalla.getvalue().count('A CIEGAS'), 2)
            self.assertEqual(pantalla.getvalue().count('PROPUESTA'), 1)  # la 3a, ya normal

            # Al volver siguen las normales, con Enter
            etiquetador.etiquetar(ruta, respuestas(['', '']), n_ciegas=2)
            df = pd.read_csv(etiquetador.ruta_etiquetas(ruta))
            self.assertEqual(df['a_ciegas'].tolist(), [1, 1, 0, 0])
            self.assertEqual(list(zip(df['vuelta'], df['nombre']))[:2], ciegas)
            # A ciegas tambien se guarda lo que habria propuesto
            self.assertEqual(df['propuesta'].tolist(), ['ok'] * 4)

    def test_repetir_otro(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, 'curvas_sesion_1.csv')
            tabla_falsa(['T1', 'T3', 'T4', 'T6']).to_csv(ruta, index=False)
            # T1: otro a ciegas; T3 y T4: otro viendola; T6: otra propuesta
            originales = pd.DataFrame({
                'vuelta': 1, 'curva': [1, 2, 3, 4], 'nombre': ['T1', 'T3', 'T4', 'T6'],
                'propuesta': ['otro', 'otro', 'otro', 'ok'],
                'etiqueta': ['otro', 'otro', 'ok', 'ok'], 'a_ciegas': [1, 0, 0, 0]})
            ruta_orig = etiquetador.ruta_etiquetas(ruta)
            originales.to_csv(ruta_orig, index=False)

            # Enter no vale; se sale a medias y se sigue
            pantalla = io.StringIO()
            with contextlib.redirect_stdout(pantalla):
                etiquetador.etiquetar(ruta, respuestas(['', '3', 'q']), repetir_otro=True)
                etiquetador.etiquetar(ruta, respuestas(['1']), repetir_otro=True)
            self.assertNotIn('PROPUESTA', pantalla.getvalue())

            nuevas = pd.read_csv(os.path.join(tmp, 'repetidas_sesion_1.csv'))
            self.assertEqual(sorted(nuevas['nombre']), ['T3', 'T4'])
            self.assertEqual(nuevas['etiqueta'].tolist(), ['gas_tarde', 'frenar_tarde'])
            self.assertEqual(nuevas['a_ciegas'].tolist(), [1, 1])
            # Las originales no cambian
            pd.testing.assert_frame_equal(pd.read_csv(ruta_orig), originales)


if __name__ == '__main__':
    unittest.main()
