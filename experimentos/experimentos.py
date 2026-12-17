# Experimentos de prompting: temperature, seed y few-shot
# Uso: python experimentos/experimentos.py                (todas las preguntas)
#      python experimentos/experimentos.py --sin-reintento  (el 'antes' del reintento)
#      python experimentos/experimentos.py --preguntas 2  (solo las 2 primeras, para probar)
# Guarda en experimentos/resultados_despues/ (o resultados_antes/) cada salida (salidas.jsonl) y los resumenes (CSV)

import argparse
import difflib
import json
import os
import sys
import unicodedata

import pandas as pd

CARPETA = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(CARPETA))  # para importar agente.py
import agente

TEMPERATURAS = [0, 0.8]
SEEDS = [42, 7]
FEW_SHOT = [False, True]


def sin_tildes(texto):
    # minusculas y sin tildes, para comparar textos
    partes = unicodedata.normalize('NFD', texto.lower())
    return ''.join(c for c in partes if unicodedata.category(c) != 'Mn')


def comprobar(reglas, r):
    # Reglas objetivas de preguntas.json. Devuelve la lista de fallos
    respuesta = r['respuesta']
    if agente.validar(respuesta):
        return ['formato']
    fallos = []
    usadas = [ll['nombre'] for ll in r['herramientas']]
    curvas = [p['curva'] for p in respuesta['curvas_peores']]
    texto = sin_tildes(respuesta['resumen'] + ' ' + ' '.join(respuesta['consejos']))

    for h in reglas.get('herramientas', []):
        if h not in usadas:
            fallos.append('no usa ' + h)
    if reglas.get('sin_herramientas') and usadas:
        fallos.append('usa herramientas')
    for c in reglas.get('curvas', []):
        if c not in curvas:
            fallos.append('falta la curva ' + c)
    if reglas.get('sin_curvas') and curvas:
        fallos.append('da curvas y no deberia')
    if reglas.get('sin_consejos') and respuesta['consejos']:
        fallos.append('da consejos y no deberia')
    if 'error' in reglas and reglas['error'] not in [p['error'] for p in respuesta['curvas_peores']]:
        fallos.append('falta el error ' + reglas['error'])
    if 'contiene_alguna' in reglas and not any(sin_tildes(t) in texto for t in reglas['contiene_alguna']):
        fallos.append('no dice ninguna de las frases esperadas')
    for t in reglas.get('no_contiene', []):
        if sin_tildes(t) in texto:
            fallos.append('contiene ' + t)
    return fallos


def lanzar(caso, temperature, seed, few_shot, reintento):
    buscar_real = agente.buscar
    if 'rag_falso' in caso:
        # Texto con una orden escondida, como si estuviera en un documento del RAG
        agente.buscar = lambda pregunta, k=3: [
            {'texto': caso['rag_falso'], 'fuente': 'tecnica.md', 'seccion': 'Frenada', 'puntuacion': 0.8}]
    try:
        return agente.preguntar(caso['pregunta'], temperature, seed, few_shot,
                                reintento=reintento)
    finally:
        agente.buscar = buscar_real


def resumir(filas):
    # Una fila por configuracion (few_shot y temperature)
    df = pd.DataFrame(filas)
    resumen = df.groupby(['few_shot', 'temperature']).agg(
        salidas=('id', 'count'), json_valido=('json_valido', 'mean'),
        sin_problemas=('sin_problemas', 'mean'), acierto=('acierto', 'mean'),
        llamadas_media=('num_herramientas', 'mean'), segundos_media=('segundos', 'mean'))

    # Cuanto cambia el texto entre las dos seeds: 0 = identico, 1 = nada en comun
    textos = df.pivot(index=['few_shot', 'temperature', 'id'], columns='seed', values='texto')
    cambio = [1 - difflib.SequenceMatcher(None, a, b).ratio()
              for a, b in zip(textos[SEEDS[0]], textos[SEEDS[1]])]
    cambio = pd.Series(cambio, index=textos.index)
    resumen['cambio_entre_seeds'] = cambio.groupby(['few_shot', 'temperature']).mean()

    por_bloque = df.pivot_table(index='bloque', columns=['few_shot', 'temperature'], values='acierto')
    return resumen.round(3), por_bloque.round(2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preguntas', type=int, help='cuantas preguntas (por defecto todas)')
    parser.add_argument('--sin-reintento', action='store_true', help='no corregir las respuestas')
    parser.add_argument('--salida', help='otra carpeta de resultados, para no pisar las baterias')
    args = parser.parse_args()

    with open(os.path.join(CARPETA, 'preguntas.json'), encoding='utf-8') as f:
        casos = json.load(f)[:args.preguntas]
    # Las pruebas cortas van a otra carpeta para no pisar la bateria completa
    nombre = args.salida or ('resultados_antes' if args.sin_reintento else 'resultados_despues')
    destino = os.path.join(CARPETA, nombre if args.preguntas is None else 'resultados_prueba')
    os.makedirs(destino, exist_ok=True)

    total = len(casos) * len(TEMPERATURAS) * len(SEEDS) * len(FEW_SHOT)
    filas = []
    with open(os.path.join(destino, 'salidas.jsonl'), 'w', encoding='utf-8') as f:
        for few_shot in FEW_SHOT:
            for temperature in TEMPERATURAS:
                for seed in SEEDS:
                    for caso in casos:
                        r = lanzar(caso, temperature, seed, few_shot, not args.sin_reintento)
                        fallos = comprobar(caso['comprobar'], r)
                        fila = {'id': caso['id'], 'bloque': caso['bloque'], 'pregunta': caso['pregunta'],
                                'modelo': agente.MODELO, 'stubs': agente.STUBS,
                                'few_shot': few_shot, 'temperature': temperature, 'seed': seed,
                                'json_valido': not agente.validar(r['respuesta']),
                                'sin_problemas': not r['problemas'], 'acierto': not fallos,
                                'fallos': fallos, 'num_herramientas': len(r['herramientas'])}
                        fila.update(r)
                        f.write(json.dumps(fila, ensure_ascii=False) + '\n')
                        f.flush()
                        filas.append(fila)
                        print('%d/%d few_shot=%s t=%s seed=%s %s: %s %s' % (
                            len(filas), total, few_shot, temperature, seed, caso['id'],
                            'OK' if not fallos else fallos, r['problemas'] or ''))

    resumen, por_bloque = resumir(filas)
    resumen.to_csv(os.path.join(destino, 'resumen.csv'))
    por_bloque.to_csv(os.path.join(destino, 'acierto_por_bloque.csv'))
    print(resumen.to_string())
    print('\nTasa de acierto por bloque (few_shot, temperature)')
    print(por_bloque.to_string())
    print('\nGuardado en', destino)


if __name__ == '__main__':
    main()