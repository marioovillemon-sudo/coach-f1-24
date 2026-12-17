# Paso 6: agente del coach
# El LLM (llama3.1 en Ollama) elige herramientas, el codigo las ejecuta
# y al final el LLM responde en JSON
# Uso: python agente.py "Resume la vuelta 8"

import json
import os
import re
import sys
import time
import unicodedata

import ollama
import pandas as pd

MODELO = 'llama3.1'
MAX_PASOS = 5           # veces como maximo que el LLM puede pedir herramientas
CARPETA = os.path.dirname(os.path.abspath(__file__))
TABLA = os.path.join(CARPETA, 'sesiones', 'austria', 'curvas_sesion_16025697761719467360.csv')
REFERENCIA = os.path.join(CARPETA, 'sesiones', 'austria', 'referencia_austria.csv')

CURVAS = ['T1', 'T3', 'T4', 'T6', 'T7', 'T9', 'T10']
# sin_dato: el LLM sabe el tiempo (historial) pero no ha pedido el error
ERRORES = ['ok', 'frenar_tarde', 'frenar_pronto', 'gas_tarde', 'otro', 'sin_dato']

STUBS = []              # herramientas que no son las de verdad

try:
    from predecir import predecir_error
except ImportError as e:
    STUBS.append('predecir_error')
    print('AVISO: predecir_error es un STUB con datos inventados (%s)' % e)

    def predecir_error(vuelta, curva):
        return {'vuelta': vuelta, 'curva': curva, 'error': 'frenar_pronto',
                'tiempo_perdido': 0.1,
                'diferencias': {'frenada_m': -10.0, 'entrada_kmh': -5.0,
                                'minima_kmh': -3.0, 'gas_m': 12.0}}

try:
    from rag import buscar
except ImportError as e:
    STUBS.append('buscar')
    print('AVISO: buscar es un STUB, no hay RAG (%s)' % e)

    def buscar(pregunta, k=3):
        return [{'texto': 'Texto de prueba: frena recto y suelta el freno poco a poco.',
                 'fuente': 'STUB', 'seccion': 'STUB', 'puntuacion': 0.0}]


# ---------- Herramientas ----------

def tabla_perdido():
    # Tiempo perdido respecto a la referencia: una fila por vuelta, una columna por curva
    tabla = pd.read_csv(TABLA)
    ref = pd.read_csv(REFERENCIA).set_index('nombre')['tiempo_curva']
    tabla['perdido'] = tabla['tiempo_curva'] - tabla['nombre'].map(ref)
    return tabla.pivot(index='vuelta', columns='nombre', values='perdido')[CURVAS].round(3)


def historial(vuelta=None):
    perdido = tabla_perdido()
    if vuelta is not None:
        fila = perdido.loc[vuelta].sort_values(ascending=False)
        return {'vuelta': vuelta,
                'perdido_por_curva': fila.to_dict(),
                'curvas_donde_mas_pierde': list(fila.index[:3])}
    # Mediana y no media: dos trompos en T4 subirian mucho la media
    mediana = perdido.median().round(3).sort_values(ascending=False)
    peores = perdido.idxmax(axis=1).value_counts()
    return {'num_vueltas': len(perdido),
            'perdido_habitual_por_curva': mediana.to_dict(),
            'curvas_donde_mas_pierde': list(mediana.index[:3]),
            'veces_que_fue_la_peor_curva': peores.to_dict()}


# Descripcion de las herramientas para el LLM
HERRAMIENTAS = [
    {'type': 'function', 'function': {
        'name': 'historial',
        'description': 'Tiempo perdido en cada curva. Con vuelta: solo esa vuelta. '
                       'Sin vuelta: lo habitual en toda la sesion.',
        'parameters': {'type': 'object', 'properties': {
            'vuelta': {'type': 'integer', 'description': 'Numero de vuelta (opcional)'}},
            'required': []}}},
    {'type': 'function', 'function': {
        'name': 'predecir_error',
        'description': 'Error cometido en una curva de una vuelta y tiempo perdido.',
        'parameters': {'type': 'object', 'properties': {
            'vuelta': {'type': 'integer', 'description': 'Numero de vuelta'},
            'curva': {'type': 'string', 'enum': CURVAS}},
            'required': ['vuelta', 'curva']}}},
    {'type': 'function', 'function': {
        'name': 'buscar',
        'description': 'Busca textos de tecnica de pilotaje, reglajes de F1 24 '
                       'y notas de las curvas de Austria.',
        'parameters': {'type': 'object', 'properties': {
            'pregunta': {'type': 'string', 'description': 'Que se quiere buscar'}},
            'required': ['pregunta']}}},
]


def leer_vuelta(valor):
    # El LLM puede mandar 8, "8" u 8.0. Devuelve (vuelta, motivo del fallo)
    try:
        vuelta = int(float(valor))
    except (TypeError, ValueError, OverflowError):
        return None, 'vuelta tiene que ser un numero y ha llegado: %s' % valor
    vueltas = list(tabla_perdido().index)
    if vuelta not in vueltas:
        return None, 'no hay datos de la vuelta %d. Vueltas con datos: %s' % (vuelta, vueltas)
    return vuelta, None


def ejecutar(nombre, argumentos):
    # Comprueba los argumentos y llama a la herramienta
    # Si algo esta mal devuelve el motivo, para que el LLM lo lea
    if nombre == 'historial':
        if argumentos.get('vuelta') in (None, '', 'null', 'None'):
            return historial()
        vuelta, motivo = leer_vuelta(argumentos['vuelta'])
        return {'error': None, 'motivo': motivo} if motivo else historial(vuelta)

    if nombre == 'predecir_error':
        vuelta, motivo = leer_vuelta(argumentos.get('vuelta'))
        if motivo:
            return {'error': None, 'motivo': motivo}
        curva = str(argumentos.get('curva')).strip().upper()
        if curva not in CURVAS:
            return {'error': None, 'motivo': 'la curva %s no existe o no se mide. '
                                             'Curvas: %s' % (curva, CURVAS)}
        return predecir_error(vuelta, curva)

    if nombre == 'buscar':
        pregunta = str(argumentos.get('pregunta') or '').strip()
        if not pregunta:
            return {'error': None, 'motivo': 'falta el argumento pregunta'}
        return buscar(pregunta, k=3)

    return {'error': None, 'motivo': 'la herramienta %s no existe' % nombre}


# ---------- Validacion de la respuesta ----------

# Esquema que Ollama obliga a cumplir al LLM en la respuesta final
ESQUEMA = {
    'type': 'object',
    'properties': {
        'resumen': {'type': 'string'},
        'curvas_peores': {'type': 'array', 'maxItems': 3, 'items': {
            'type': 'object',
            'properties': {'curva': {'type': 'string', 'enum': CURVAS},
                           'error': {'type': 'string', 'enum': ERRORES},
                           'tiempo_perdido': {'type': 'number'}},
            'required': ['curva', 'error', 'tiempo_perdido']}},
        'consejos': {'type': 'array', 'maxItems': 3, 'items': {'type': 'string'}}},
    'required': ['resumen', 'curvas_peores', 'consejos']}


def leer_json(texto):
    # Devuelve None si el texto no es JSON
    try:
        return json.loads(texto)
    except ValueError:
        return None


def validar(respuesta):
    # Formato: claves, tipos, curvas y errores permitidos. Devuelve la lista de problemas
    if not isinstance(respuesta, dict):
        return ['la respuesta no es un objeto JSON']
    problemas = []
    if set(respuesta) != {'resumen', 'curvas_peores', 'consejos'}:
        problemas.append('claves incorrectas: %s' % sorted(respuesta))
    resumen = respuesta.get('resumen')
    if not isinstance(resumen, str) or not resumen.strip():
        problemas.append('resumen tiene que ser un texto no vacio')
    consejos = respuesta.get('consejos')
    if not isinstance(consejos, list) or not all(isinstance(c, str) for c in consejos):
        problemas.append('consejos tiene que ser una lista de textos')
    peores = respuesta.get('curvas_peores')
    if not isinstance(peores, list):
        return problemas + ['curvas_peores tiene que ser una lista']
    for p in peores:
        if not isinstance(p, dict) or set(p) != {'curva', 'error', 'tiempo_perdido'}:
            problemas.append('curva mal formada: %s' % p)
            continue
        if p['curva'] not in CURVAS:
            problemas.append('curva no permitida: %s' % p['curva'])
        if p['error'] not in ERRORES:
            problemas.append('error no permitido: %s' % p['error'])
        if type(p['tiempo_perdido']) not in (int, float):
            problemas.append('tiempo_perdido no es un numero: %s' % p['tiempo_perdido'])
    return problemas


def datos_vistos(llamadas):
    # (curva, error, tiempo) que han devuelto de verdad las herramientas
    vistos = []
    for ll in llamadas:
        r = ll['resultado']
        if ll['nombre'] == 'predecir_error' and r.get('error'):
            vistos.append((r['curva'], r['error'], r['tiempo_perdido']))
            vistos.append((r['curva'], 'sin_dato', r['tiempo_perdido']))
        if ll['nombre'] == 'historial':
            tiempos = r.get('perdido_por_curva') or r.get('perdido_habitual_por_curva') or {}
            for curva, tiempo in tiempos.items():
                vistos.append((curva, 'sin_dato', tiempo))
    return vistos


def comprobar_datos(respuesta, llamadas):
    # Cada curva de curvas_peores tiene que salir de una herramienta, no inventada
    problemas = []
    vistos = datos_vistos(llamadas)
    for p in respuesta['curvas_peores']:
        iguales = [v for v in vistos if v[0] == p['curva'] and v[1] == p['error']
                   and abs(v[2] - p['tiempo_perdido']) <= 0.006]  # deja redondear a 2 decimales
        if not iguales:
            problemas.append('dato que no viene de las herramientas: %s %s %s'
                             % (p['curva'], p['error'], p['tiempo_perdido']))
    return problemas


# ---------- Comprobacion del texto libre (resumen y consejos) ----------

# Numeros con unidad: 0.22 segundos, 44 m, 17,4 km/h
NUMERO = re.compile(r'(\d+(?:[.,]\d+)?) ?(segundos|segundo|s|metros|metro|m/s|m|km/h)(?![a-z/])')
UNIDADES = {'segundos': 's', 'segundo': 's', 's': 's', 'metros': 'm', 'metro': 'm', 'm': 'm',
            'km/h': 'km/h', 'm/s': 'm/s'}

# Lo que puede decir una frase, la diferencia que lo confirma y el signo que deberia tener
# 'antes de girar' no es frenar pronto, pero 'antes de tiempo' si
PRONTO = r'(pronto|temprano|antes de tiempo|antes(?! de\b))'
CAUSAS = [
    ('frenar_pronto', r'\b(fren\w*( [^ ,]+){0,3} ' + PRONTO + r'|adelant\w*( \w+){0,4} (freno|frenada))',
     'frenada_m', -1),
    ('frenar_tarde', r'\b(fren\w*( [^ ,]+){0,3} tarde|(retras|retard)\w*( \w+){0,4} (freno|frenada))',
     'frenada_m', 1),
    ('gas_pronto', r'\b(gas|aceler\w*)( [^ ,]+){0,3} ' + PRONTO, 'gas_m', -1),
    ('gas_tarde', r'\b(gas|aceler\w*)( [^ ,]+){0,3} tarde', 'gas_m', 1),
]


def normalizar(texto):
    # minusculas, sin tildes y con 'frenar_tarde' como 'frenar tarde'
    letras = unicodedata.normalize('NFD', texto.lower().replace('_', ' '))
    return ''.join(c for c in letras if unicodedata.category(c) != 'Mn')


def leer_numeros(texto):
    # Lista de (valor, unidad, decimales escritos)
    lista = []
    for numero, unidad in NUMERO.findall(normalizar(texto)):
        numero = numero.replace(',', '.')
        decimales = len(numero.split('.')[1]) if '.' in numero else 0
        lista.append((float(numero), UNIDADES[unidad], decimales))
    return lista


def numeros_vistos(llamadas):
    # (valor, unidad) que han devuelto las herramientas. Sin signo: el texto dice '5 m antes'
    vistos = [(abs(tiempo), 's') for curva, error, tiempo in datos_vistos(llamadas)]
    for ll in llamadas:
        r = ll['resultado']
        if ll['nombre'] == 'predecir_error' and r.get('error'):
            if r.get('tiempo_estimado') is not None:
                vistos.append((abs(r['tiempo_estimado']), 's'))
            for nombre, valor in r['diferencias'].items():
                if valor is not None:
                    vistos.append((abs(valor), 'm' if nombre.endswith('_m') else 'km/h'))
        if ll['nombre'] == 'buscar' and isinstance(r, list):
            for trozo in r:
                vistos += [(valor, unidad) for valor, unidad, d in leer_numeros(trozo['texto'])]
    return vistos


def comprobar_texto(respuesta, llamadas, pregunta):
    # El resumen y los consejos no pueden contradecir a las herramientas
    problemas = []

    texto = normalizar(' '.join([respuesta['resumen']] + respuesta['consejos']))

    # 1. Cada numero con unidad tiene que haber salido de una herramienta
    vistos = numeros_vistos(llamadas)
    for valor, unidad, decimales in leer_numeros(texto):
        margen = max(0.006, 0.5 * 10 ** -decimales)     # deja redondear
        if not any(u == unidad and abs(v - valor) <= margen + 1e-9 for v, u in vistos):
            problemas.append('numero que no viene de las herramientas: %g %s' % (valor, unidad))

    # 2. Solo puede hablar de vueltas que existen o que estan en la pregunta
    # (el ejemplo del prompt usa la vuelta 900 y a veces la copia)
    permitidas = [str(v) for v in tabla_perdido().index]
    permitidas += re.findall(r'vuelta (\d+)', normalizar(pregunta))
    for vuelta in set(re.findall(r'vuelta (\d+)', texto)):
        if vuelta not in permitidas:
            problemas.append('habla de la vuelta %s, que no existe ni esta en la pregunta' % vuelta)

    # 3. La causa que dice de cada curva tiene que cuadrar con predecir_error
    predichas = {ll['resultado']['curva']: ll['resultado'] for ll in llamadas
                 if ll['nombre'] == 'predecir_error' and ll['resultado'].get('error')}
    # En el resumen 'frenas antes' cuenta lo que paso. En un consejo 'frena antes' es lo
    # que hay que hacer, o sea, que paso lo contrario: por eso el signo se da la vuelta
    frases = [(f, 1) for f in re.split(r'[.;:] ', normalizar(respuesta['resumen']))]
    for consejo in respuesta['consejos']:
        frases += [(f, -1) for f in re.split(r'[.;:] ', normalizar(consejo))]
    # 'en t1 frenas pronto y en t9 das gas tarde' son dos frases, una por curva
    partidas = []
    for frase, sentido in frases:
        trozos = re.split(r'(?=\ben t\d)', frase) if frase.strip().startswith('en t') else [frase]
        partidas += [(t, sentido) for t in trozos]
    for frase, sentido in partidas:
        if re.search(r'\b(no|evita\w*|sin|suelt\w*|solt\w*)\b', frase):
            continue    # negaciones y 'suelta el freno antes' no se juzgan
        curvas = [c for c in CURVAS if re.search(r'\b%s\b' % c.lower(), frase)]
        if not curvas and len(predichas) == 1:
            curvas = list(predichas)    # solo se habla de una curva
        for causa, patron, diferencia, signo in CAUSAS:
            if len(curvas) != 1 or not re.search(patron, frase):
                continue    # con dos curvas en la frase no se sabe de cual habla
            curva = curvas[0]
            if curva not in predichas:
                if sentido == 1:
                    problemas.append('dice %s en %s sin haber mirado el error' % (causa, curva))
                continue
            p = predichas[curva]
            valor = p['diferencias'].get(diferencia)
            if sentido == 1 and causa == p['error']:
                continue
            if valor is not None and valor * signo * sentido < 0:
                problemas.append('en %s el texto "%s" no cuadra: %s = %s y el error es %s'
                                 % (curva, frase.strip(), diferencia, valor, p['error']))
    return problemas


def comprobar(texto, llamadas, pregunta):
    # Todas las comprobaciones de una respuesta. Devuelve (respuesta, problemas)
    respuesta = leer_json(texto)
    if respuesta is None:
        return None, ['la respuesta no es JSON valido']
    problemas = validar(respuesta)
    if not problemas:
        problemas = comprobar_datos(respuesta, llamadas)
        problemas += comprobar_texto(respuesta, llamadas, pregunta)
    return respuesta, problemas


# ---------- Agente ----------

def mensajes_iniciales(pregunta, few_shot):
    with open(os.path.join(CARPETA, 'prompts', 'system.md'), encoding='utf-8') as f:
        mensajes = [{'role': 'system', 'content': f.read()}]
    if few_shot:
        with open(os.path.join(CARPETA, 'prompts', 'few_shot.json'), encoding='utf-8') as f:
            ejemplos = json.load(f)
        for e in ejemplos:
            # Cada ejemplo es una conversacion entera: pregunta, herramientas y respuesta
            mensajes.append({'role': 'user', 'content': e['pregunta']})
            for h in e['herramientas']:
                mensajes.append({'role': 'assistant', 'content': '', 'tool_calls': [
                    {'function': {'name': h['nombre'], 'arguments': h['argumentos']}}]})
                mensajes.append(mensaje_herramienta(h['nombre'], h['resultado']))
            mensajes.append({'role': 'assistant', 'content': json.dumps(e['respuesta'])})
    mensajes.append({'role': 'user', 'content': pregunta})
    return mensajes


def mensaje_herramienta(nombre, resultado):
    return {'role': 'tool', 'tool_name': nombre,
            'content': json.dumps(resultado, ensure_ascii=False)}


def preguntar(pregunta, temperature=0, seed=42, few_shot=True, chat=None, reintento=True):
    # reintento: si la respuesta tiene datos inventados, se pide corregirla una vez
    # chat: funcion que llama al LLM. En los tests se cambia por una falsa
    chat = chat or ollama.chat
    inicio = time.time()
    opciones = {'temperature': temperature, 'seed': seed, 'num_ctx': 8192, 'num_predict': 700}
    mensajes = mensajes_iniciales(pregunta, few_shot)
    llamadas = []
    problemas = []

    # 1. El LLM pide herramientas hasta que no necesita mas o llega al limite
    for paso in range(MAX_PASOS):
        r = chat(model=MODELO, messages=mensajes, tools=HERRAMIENTAS, options=opciones)
        pedidas = r['message'].get('tool_calls')
        mensajes.append(r['message'])   # tambien si es texto: puede ser una negativa
        if not pedidas:
            break
        for p in pedidas:
            nombre = p['function']['name']
            argumentos = dict(p['function']['arguments'] or {})
            try:
                resultado = ejecutar(nombre, argumentos)
            except Exception as e:
                resultado = {'error': None, 'motivo': 'la herramienta ha fallado: %s' % e}
                problemas.append('fallo en %s: %s' % (nombre, e))
            llamadas.append({'nombre': nombre, 'argumentos': argumentos, 'resultado': resultado})
            mensajes.append(mensaje_herramienta(nombre, resultado))
    else:
        problemas.append('limite de %d pasos alcanzado' % MAX_PASOS)

    # 2. Respuesta final. Si el ultimo texto ya es un JSON correcto, vale ese
    # Si no, se pide otra vez sin herramientas y con el esquema JSON
    texto = r['message']['content'] or ''
    if validar(leer_json(texto)):
        mensajes.append({'role': 'user', 'content':
                         'Escribe tu respuesta final en JSON (resumen, curvas_peores y consejos), '
                         'solo con lo que han devuelto las herramientas y cumpliendo tus reglas.'})
        r = chat(model=MODELO, messages=mensajes, format=ESQUEMA, options=opciones)
        texto = r['message']['content']

    # 3. Comprobar la respuesta
    respuesta, fallos = comprobar(texto, llamadas, pregunta)
    primer_intento = {'texto': texto, 'problemas': fallos}

    # 4. Un solo reintento, diciendole que ha fallado. Se queda la que tenga menos fallos
    if fallos and reintento:
        mensajes.append({'role': 'assistant', 'content': texto})
        mensajes.append({'role': 'user', 'content':
                         'Tu respuesta tiene estos fallos:\n- ' + '\n- '.join(fallos) +
                         '\nEscribe el JSON otra vez corregido. Usa solo datos de las herramientas '
                         'y quita lo que no venga de ellas.'})
        r = chat(model=MODELO, messages=mensajes, format=ESQUEMA, options=opciones)
        respuesta2, fallos2 = comprobar(r['message']['content'], llamadas, pregunta)
        if len(fallos2) < len(fallos):
            texto, respuesta, fallos = r['message']['content'], respuesta2, fallos2

    return {'respuesta': respuesta, 'texto': texto, 'herramientas': llamadas,
            'problemas': problemas + fallos, 'primer_intento': primer_intento,
            'segundos': round(time.time() - inicio, 2)}


def main():
    if len(sys.argv) < 2:
        print('Uso: python agente.py "pregunta"')
        return
    r = preguntar(sys.argv[1])
    print('Herramientas usadas:')
    for ll in r['herramientas']:
        print('  %s %s' % (ll['nombre'], ll['argumentos']))
        print('    ->', json.dumps(ll['resultado'], ensure_ascii=False)[:300])
    print('Respuesta:')
    print(json.dumps(r['respuesta'], indent=2, ensure_ascii=False) if r['respuesta'] else r['texto'])
    print('Problemas:', r['problemas'] or 'ninguno')
    print('Segundos:', r['segundos'])


if __name__ == '__main__':
    main()