# Datos fijos de cada circuito: longitud y metros (inicio, fin) de cada curva
# Al ser fijos, todas las sesiones se miden en los mismos metros y se pueden comparar
# El circuito de una sesion se sabe por su carpeta: sesiones/austria/

import os

CIRCUITOS = {
    # Red Bull Ring (nombres confirmados con un mapa)
    # Metros sacados con el detector de curvas.py en la sesion del 16/12/2026
    # T2, T5 y T8 no estan: se hacen a fondo y el detector no las saca
    'austria': {
        'longitud': 4323.0,
        'curvas': {
            'T1': (415.0, 500.0),
            'T3': (1370.0, 1435.0),     # Remus
            'T4': (2175.0, 2270.0),     # Schlossgold
            'T6': (2640.0, 2850.0),     # Rauch
            'T7': (2975.0, 3135.0),     # Wurth
            'T9': (3730.0, 3870.0),     # Rindt
            'T10': (3960.0, 4050.0),
        },
    },
}


def circuito_de(ruta):
    # Circuito segun la carpeta del fichero, o None si no es una carpeta de circuito
    carpeta = os.path.basename(os.path.dirname(os.path.abspath(ruta))).lower()
    return carpeta if carpeta in CIRCUITOS else None
