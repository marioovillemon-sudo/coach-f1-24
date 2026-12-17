# Formatos de los paquetes UDP de F1 24 (packetFormat 2024)
# Compartido por grabador.py y simulador.py

import struct

FORMATO_JUEGO = 2024
NUM_COCHES = 22

# Ids de paquete que usamos
ID_MOTION = 0
ID_LAP_DATA = 2
ID_CAR_TELEMETRY = 6

# Cabecera comun (29 bytes)
# packetFormat, gameYear, major, minor, packetVersion, packetId,
# sessionUID, sessionTime, frameIdentifier, overallFrameIdentifier,
# playerCarIndex, secondaryPlayerCarIndex
CABECERA = struct.Struct('<HBBBBBQfIIBB')

# Motion: un bloque de 60 bytes por coche
# posX, posY, posZ, velX, velY, velZ,
# forwardDir X/Y/Z, rightDir X/Y/Z (int16),
# gLat, gLong, gVert, yaw, pitch, roll
MOTION_COCHE = struct.Struct('<ffffffhhhhhhffffff')

# Lap Data: un bloque de 57 bytes por coche
LAP_COCHE = struct.Struct('<IIHBHBHBHBfffBBBBBBBBBBBBBBBHHBfB')
# Indices de los campos que nos interesan dentro del bloque
LAP_TIEMPO_MS = 1        # currentLapTimeInMS
LAP_DISTANCIA = 10       # lapDistance
LAP_NUM_VUELTA = 14      # currentLapNum
LAP_SECTOR = 17          # sector (0, 1, 2)
LAP_INVALIDA = 18        # currentLapInvalid
LAP_EXTRA = struct.Struct('<BB')  # timeTrialPBCarIdx, timeTrialRivalCarIdx

# Car Telemetry: un bloque de 60 bytes por coche
# speed, throttle, steer, brake, clutch, gear, rpm, drs,
# revLightsPercent, revLightsBitValue, brakesTemp[4],
# tyresSurfaceTemp[4], tyresInnerTemp[4], engineTemp,
# tyresPressure[4], surfaceType[4]
TELE_COCHE = struct.Struct('<HfffBbHBBH4H4B4BH4f4B')
TELE_EXTRA = struct.Struct('<BBb')  # mfdPanelIndex, mfdPanelIndexSecondary, suggestedGear

# Tamanos totales de cada paquete
TAM_MOTION = CABECERA.size + NUM_COCHES * MOTION_COCHE.size                          # 1349
TAM_LAP_DATA = CABECERA.size + NUM_COCHES * LAP_COCHE.size + LAP_EXTRA.size          # 1285
TAM_CAR_TELEMETRY = CABECERA.size + NUM_COCHES * TELE_COCHE.size + TELE_EXTRA.size   # 1352

# Columnas del CSV, en este orden
COLUMNAS = [
    'sesion', 'frame', 'vuelta', 'distancia_vuelta', 'tiempo', 'sector',
    'vuelta_invalida', 'velocidad', 'acelerador', 'freno', 'volante',
    'marcha', 'rpm', 'drs', 'g_lateral', 'g_longitudinal', 'pos_x', 'pos_z',
]
