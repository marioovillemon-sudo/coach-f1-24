# Paso 4: tabla de datos para los modelos
# Una fila por curva: diferencias con la referencia, etiqueta de Mario y tiempo perdido
# Uso: python dataset.py   (guarda resultados/dataset.csv)

import os

import pandas as pd
from sklearn.model_selection import train_test_split

CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sesiones', 'austria')
SESION = 'sesion_16025697761719467360.csv'
TABLA = os.path.join(CARPETA, 'curvas_' + SESION)    # coach_vivo.py la cambia por la de hoy
RESULTADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resultados')
SEED = 42

# Variables de entrada: esta curva menos la de referencia
VARIABLES = ['d_frenada', 'd_entrada', 'd_minima', 'd_punto_minima', 'd_gas', 'frena']


def calcular_diferencias(tabla, ref):
    # Anade las variables de entrada y el tiempo perdido a la tabla de curvas
    datos = tabla.copy()
    for nueva, columna in [('d_frenada', 'punto_frenada'), ('d_entrada', 'vel_entrada'),
                           ('d_minima', 'vel_minima'), ('d_punto_minima', 'punto_minima'),
                           ('d_gas', 'punto_gas'), ('d_tiempo', 'tiempo_curva')]:
        datos[nueva] = datos[columna] - datos['nombre'].map(ref[columna])
    # Sin frenada: se marca en la columna frena y la diferencia se pone a 0
    datos['frena'] = datos['punto_frenada'].notna().astype(int)
    datos['d_frenada'] = datos['d_frenada'].fillna(0)
    return datos


def cargar_tabla():
    # Tabla de curvas con diferencias, sin etiquetas (la usa tambien el agente)
    tabla = pd.read_csv(TABLA)
    ref = pd.read_csv(os.path.join(CARPETA, 'referencia_austria.csv')).set_index('nombre')
    return calcular_diferencias(tabla, ref)


def cargar():
    tabla = cargar_tabla()
    etiquetas = pd.read_csv(os.path.join(CARPETA, 'etiquetas_' + SESION))

    # Unir por vuelta + nombre (el numero de curva puede cambiar)
    datos = tabla.drop(columns='curva').merge(etiquetas, on=['vuelta', 'nombre'])

    # Curva sin gas a fondo: no se puede medir d_gas, se quita
    datos = datos[datos['d_gas'].notna()].reset_index(drop=True)

    # entrar_pasado se une a frenar_tarde solo para el modelo
    datos['clase'] = datos['etiqueta'].replace('entrar_pasado', 'frenar_tarde')
    datos['regla'] = datos['propuesta'].replace('entrar_pasado', 'frenar_tarde')

    # Marcas para los analisis, no son variables del modelo
    datos['vista_otro'] = (datos['propuesta'] == 'otro') & (datos['a_ciegas'] == 0)
    datos['trompo'] = (datos['nombre'] == 'T4') & datos['vuelta'].isin([14, 25])

    columnas = ['vuelta', 'nombre'] + VARIABLES + ['d_tiempo', 'clase', 'regla',
                                                   'a_ciegas', 'vista_otro', 'trompo']
    return datos[columnas]


def repartir(datos):
    # 70 % train y 30 % test, manteniendo la proporcion de cada clase
    return train_test_split(datos, test_size=0.3, random_state=SEED, stratify=datos['clase'])


def main():
    os.makedirs(RESULTADOS, exist_ok=True)
    datos = cargar()
    train, test = repartir(datos)
    datos.to_csv(os.path.join(RESULTADOS, 'dataset.csv'), index=False)
    print('Curvas:', len(datos), ' train:', len(train), ' test:', len(test))
    print(pd.DataFrame({'total': datos['clase'].value_counts(),
                        'train': train['clase'].value_counts(),
                        'test': test['clase'].value_counts()}))


if __name__ == '__main__':
    main()
