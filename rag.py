# Paso 5: RAG con Qdrant y embeddings locales
# Uso: python rag.py               (indexa docs_rag/ entera y dice cuantos trozos hay)
#      python rag.py "pregunta"    (muestra los trozos mas parecidos)
# Necesita Ollama abierto con el modelo nomic-embed-text

import glob
import os
import re
import sys
import unicodedata

import ollama
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA_DOCS = os.path.join(AQUI, 'docs_rag')
CARPETA_DB = os.path.join(AQUI, 'qdrant_db')
COLECCION = 'coach_f1'
MODELO = 'nomic-embed-text'
DIMENSIONES = 768    # tamano del vector que da nomic-embed-text
# nomic-embed-text se entreno con un prefijo que dice para que es cada texto:
# uno para lo que se guarda y otro para la pregunta
PREFIJO_DOC = 'search_document: '
PREFIJO_PREGUNTA = 'search_query: '

# Chunking: primero se corta por secciones (##), porque cada una trata un solo tema
# (una curva, un error, un reglaje). Si la seccion es mas larga que TAMANO se parte
# en trozos, y cada trozo repite el final del anterior para no cortar una idea
# 800 porque caben enteras casi todas las secciones y fue de los tamanos con mas
# aciertos (python test_rag.py medir)
TAMANO = 800         # maximo de caracteres del cuerpo de un trozo
SOLAPE = 150         # caracteres (como mucho) que se repiten entre trozos seguidos
K = 3                # trozos que devuelve la busqueda

# Si la pregunta nombra una de estas, su seccion sale siempre (ver elegir)
CLAVES = ['t%d' % n for n in range(1, 11)]
CLAVES += ['frenar_tarde', 'entrar_pasado', 'frenar_pronto', 'gas_tarde']


def leer_secciones(ruta):
    # Devuelve el titulo del documento (#) y una lista de (seccion, texto)
    titulo = ''
    secciones = []
    with open(ruta, encoding='utf-8') as f:
        for linea in f.read().splitlines():
            if linea.startswith('## '):
                secciones.append([linea[3:].strip(), ''])
            elif linea.startswith('# '):
                titulo = linea[2:].strip()
            elif secciones:
                secciones[-1][1] += linea + '\n'
    # Las fuentes son enlaces: no responden preguntas y solo meterian ruido
    return titulo, [(s, t.strip()) for s, t in secciones if s != 'Fuentes']


def partir(texto, tamano=TAMANO, solape=SOLAPE):
    # Parte un texto en trozos de como mucho `tamano` caracteres, sin cortar palabras
    trozos = []
    inicio = 0
    while len(texto) - inicio > tamano:
        fin = texto.rfind(' ', inicio, inicio + tamano)
        trozos.append(texto[inicio:fin])
        # El siguiente empieza `solape` caracteres antes, al principio de una palabra
        inicio = texto.find(' ', fin - solape) + 1
    trozos.append(texto[inicio:])
    return trozos


def crear_trozos(tamano=TAMANO, solape=SOLAPE):
    # Todos los trozos de todos los documentos
    lista = []
    for ruta in sorted(glob.glob(os.path.join(CARPETA_DOCS, '*.md'))):
        titulo, secciones = leer_secciones(ruta)
        for seccion, contenido in secciones:
            for trozo in partir(contenido, tamano, solape):
                # Con el titulo y la seccion delante, el trozo se entiende solo
                lista.append({'texto': titulo + ' - ' + seccion + '\n' + trozo,
                              'fuente': os.path.basename(ruta),
                              'seccion': seccion})
    return lista


def sin_tildes(texto):
    # Los documentos estan sin tildes: la pregunta se deja igual
    letras = unicodedata.normalize('NFD', texto)
    return ''.join(c for c in letras if unicodedata.category(c) != 'Mn')


def embeddings(textos, prefijo):
    respuesta = ollama.embed(model=MODELO, input=[prefijo + t for t in textos])
    return respuesta['embeddings']


def indexar(carpeta_db=CARPETA_DB, tamano=TAMANO, solape=SOLAPE):
    # Borra la coleccion y la crea de nuevo con todos los documentos
    trozos = crear_trozos(tamano, solape)
    vectores = embeddings([t['texto'] for t in trozos], PREFIJO_DOC)
    puntos = [PointStruct(id=i, vector=vectores[i], payload=trozos[i])
              for i in range(len(trozos))]

    cliente = QdrantClient(path=carpeta_db)
    try:
        if cliente.collection_exists(COLECCION):
            cliente.delete_collection(COLECCION)
        cliente.create_collection(
            COLECCION,
            vectors_config=VectorParams(size=DIMENSIONES, distance=Distance.COSINE))
        cliente.upsert(COLECCION, puntos)
    finally:
        # En modo local solo un proceso puede tener abierta la carpeta
        cliente.close()
    return len(trozos)


def claves_en(texto):
    # Curvas y errores que nombra un texto. 'curva 9' cuenta como 't9'
    texto = re.sub(r'curva (\d+)', r't\1', sin_tildes(texto).lower())
    palabras = re.findall(r'\w+', texto)
    return [c for c in CLAVES if c in palabras]


def elegir(puntos, pregunta, k):
    # puntos: todos los trozos, de mas a menos parecido
    # Primero el mejor trozo de cada curva o error que nombra la pregunta, porque
    # el modelo no distingue bien 'T5' de 'T8'. El resto, los mas parecidos
    elegidos = []
    for clave in claves_en(pregunta):
        for p in puntos:
            if clave in claves_en(p.payload['seccion']):
                if p not in elegidos:
                    elegidos.append(p)
                break
    for p in puntos:
        if p not in elegidos:
            elegidos.append(p)
    return sorted(elegidos[:k], key=lambda p: p.score, reverse=True)


def buscar(pregunta, k=K, carpeta_db=CARPETA_DB):
    # Devuelve k trozos, de mejor a peor puntuacion (parecido coseno)
    vector = embeddings([sin_tildes(pregunta)], PREFIJO_PREGUNTA)[0]

    cliente = QdrantClient(path=carpeta_db)
    existe = cliente.collection_exists(COLECCION)
    cliente.close()
    if not existe:
        indexar(carpeta_db)

    cliente = QdrantClient(path=carpeta_db)
    try:
        # Son pocos trozos: se piden todos y se eligen k
        total = cliente.count(COLECCION).count
        puntos = cliente.query_points(COLECCION, query=vector, limit=total).points
    finally:
        cliente.close()
    return [{'texto': p.payload['texto'], 'fuente': p.payload['fuente'],
             'seccion': p.payload['seccion'], 'puntuacion': float(p.score)}
            for p in elegir(puntos, pregunta, k)]


def main():
    if len(sys.argv) < 2:
        print('Indexados', indexar(), 'trozos en', CARPETA_DB)
        return
    for r in buscar(' '.join(sys.argv[1:])):
        print('%.3f  %s  [%s]' % (r['puntuacion'], r['fuente'], r['seccion']))
        print(r['texto'])
        print()


if __name__ == '__main__':
    main()
