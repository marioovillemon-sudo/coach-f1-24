# Tests del agente con un LLM falso (no hace falta Ollama)
# y uno real con llama3.1, que se salta si el modelo no esta descargado
# Uso: python -m unittest test_agente.py

import json
import unittest

import ollama

import agente


class LLMFalso:
    # Devuelve las respuestas preparadas, en orden, y apunta lo que recibe
    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.recibido = []

    def __call__(self, **kwargs):
        self.recibido.append(dict(kwargs, messages=list(kwargs['messages'])))
        return {'message': self.respuestas.pop(0)}


def pide(nombre, **argumentos):
    return {'role': 'assistant', 'content': '',
            'tool_calls': [{'function': {'name': nombre, 'arguments': argumentos}}]}


def dice(texto):
    return {'role': 'assistant', 'content': texto}


def final(peores):
    return dice(json.dumps({'resumen': 'Resumen', 'curvas_peores': peores, 'consejos': ['Consejo']}))


def modelo_descargado():
    try:
        return any(m.model.startswith(agente.MODELO) for m in ollama.list().models)
    except Exception:
        return False  # Ollama no esta en marcha


class TestValidar(unittest.TestCase):
    def test_correcta(self):
        r = {'resumen': 'a', 'curvas_peores': [{'curva': 'T1', 'error': 'otro', 'tiempo_perdido': 0.1}],
             'consejos': []}
        self.assertEqual(agente.validar(r), [])

    def test_incorrectas(self):
        bien = {'resumen': 'a', 'curvas_peores': [], 'consejos': []}
        malas = [None, [], {'resumen': 'a'}, dict(bien, extra=1), dict(bien, resumen=''),
                 dict(bien, consejos='uno'), dict(bien, consejos=[1]), dict(bien, curvas_peores='T1'),
                 dict(bien, curvas_peores=['T1']),
                 dict(bien, curvas_peores=[{'curva': 'T2', 'error': 'ok', 'tiempo_perdido': 0}]),
                 dict(bien, curvas_peores=[{'curva': 'T1', 'error': 'derrape', 'tiempo_perdido': 0}]),
                 dict(bien, curvas_peores=[{'curva': 'T1', 'error': 'ok', 'tiempo_perdido': '0.1'}])]
        for mala in malas:
            self.assertEqual(len(agente.validar(mala)) > 0, True, mala)


class TestHerramientas(unittest.TestCase):
    def test_historial_de_una_vuelta(self):
        h = agente.historial(8)
        self.assertEqual(h['curvas_donde_mas_pierde'][0], 'T3')
        self.assertEqual(h['perdido_por_curva']['T3'], 0.228)  # 7.772 - 7.544
        self.assertEqual(h['perdido_por_curva']['T4'], 0)      # la referencia de T4 es la vuelta 8

    def test_historial_general(self):
        h = agente.historial()
        self.assertEqual(h['num_vueltas'], 25)
        self.assertEqual(h['curvas_donde_mas_pierde'][:2], ['T4', 'T3'])
        self.assertEqual(sum(h['veces_que_fue_la_peor_curva'].values()), 25)

    def test_vuelta_como_texto(self):
        self.assertEqual(agente.ejecutar('historial', {'vuelta': '8'}), agente.historial(8))
        self.assertEqual(agente.ejecutar('historial', {'vuelta': ''}), agente.historial())

    def test_argumentos_malos(self):
        casos = [('historial', {'vuelta': 99}), ('historial', {'vuelta': 'ocho'}),
                 ('predecir_error', {}), ('predecir_error', {'vuelta': 8}),
                 ('predecir_error', {'vuelta': 8, 'curva': 'T2'}),
                 ('buscar', {}), ('borrar_todo', {})]
        for nombre, argumentos in casos:
            r = agente.ejecutar(nombre, argumentos)
            self.assertIsNone(r['error'])
            self.assertTrue(r['motivo'])


class TestTexto(unittest.TestCase):
    # Vuelta 22, T1: freno 2.9 m mas tarde que en la referencia y el error es 'otro'
    LLAMADAS = [{'nombre': 'predecir_error', 'argumentos': {'vuelta': 22, 'curva': 'T1'},
                 'resultado': {'vuelta': 22, 'curva': 'T1', 'error': 'otro',
                               'tiempo_perdido': 0.236, 'tiempo_estimado': 0.3,
                               'diferencias': {'frenada_m': 2.9, 'entrada_kmh': -4.0,
                                               'minima_kmh': -9.0, 'gas_m': None}}}]

    def problemas(self, resumen, consejo='Mira al vertice.'):
        r = {'resumen': resumen, 'curvas_peores': [], 'consejos': [consejo]}
        return len(agente.comprobar_texto(r, self.LLAMADAS, 'Resume la vuelta 22'))

    def test_textos_correctos(self):
        for texto in ['En T1 pierdes 0.24 segundos y frenas 2.9 m mas tarde.',
                      'En T1 frenas tarde y pasas 9 km/h mas lento.',
                      'En T1 no frenas pronto.',
                      'Suelta el freno justo antes de girar.',
                      'Solo hay datos desde la vuelta 1.',
                      'En la vuelta 22 das gas tarde en T1.']:    # sin dato de gas no se juzga
            self.assertEqual(self.problemas(texto), 0, texto)
        self.assertEqual(self.problemas('Bien.', 'En T1 frena un poco antes.'), 0)
        self.assertEqual(self.problemas('Bien.', 'En T1 suelta el freno mas tarde.'), 0)

    def test_textos_que_contradicen(self):
        for texto in ['En T1 frenas antes de tiempo.',            # freno mas tarde
                      'En T1 frenaste demasiado pronto.',
                      'En T1 pierdes 5 segundos.',                # numero inventado
                      'En T1 frenas pronto y en T9 pierdes tiempo.',
                      'En T1 frenas 0.2 m/s mas lento.',
                      'En T4 frenas tarde.',                      # curva sin consultar
                      'En la vuelta 900 fuiste lento.']:          # vuelta del ejemplo
            self.assertEqual(self.problemas(texto), 1, texto)
        # Si ya freno tarde, el consejo no puede ser frenar mas tarde
        self.assertEqual(self.problemas('Bien.', 'En T1 retrasa el punto de frenada.'), 1)


class TestAgente(unittest.TestCase):
    def setUp(self):
        # predecir_error fijo: el test no depende del modelo entrenado
        self.original = agente.predecir_error
        agente.predecir_error = lambda vuelta, curva: {
            'vuelta': vuelta, 'curva': curva, 'error': 'gas_tarde', 'tiempo_perdido': 0.102,
            'diferencias': {}}

    def tearDown(self):
        agente.predecir_error = self.original

    def test_recorrido_normal(self):
        llm = LLMFalso([pide('predecir_error', vuelta='8', curva='t1'), dice(''),
                        final([{'curva': 'T1', 'error': 'gas_tarde', 'tiempo_perdido': 0.1}])])
        r = agente.preguntar('Que paso en T1 en la vuelta 8?', chat=llm)
        self.assertEqual(r['problemas'], [])
        self.assertEqual(r['herramientas'][0]['nombre'], 'predecir_error')
        # El LLM ha recibido el resultado de la herramienta
        ultimo = llm.recibido[1]['messages'][-1]
        self.assertEqual(ultimo['role'], 'tool')
        self.assertIn('gas_tarde', ultimo['content'])
        # La respuesta final se pide con el esquema y sin herramientas
        self.assertEqual(llm.recibido[2]['format'], agente.ESQUEMA)
        self.assertNotIn('tools', llm.recibido[2])

    def test_json_a_la_primera(self):
        # Si el primer texto ya es un JSON correcto no se vuelve a llamar al LLM
        llm = LLMFalso([final([])])
        r = agente.preguntar('hola', chat=llm)
        self.assertEqual(r['problemas'], [])
        self.assertEqual(len(llm.recibido), 1)

    def test_datos_inventados(self):
        inventadas = [
            {'curva': 'T9', 'error': 'gas_tarde', 'tiempo_perdido': 0.102},     # curva no consultada
            {'curva': 'T1', 'error': 'frenar_tarde', 'tiempo_perdido': 0.102},  # otro error
            {'curva': 'T1', 'error': 'gas_tarde', 'tiempo_perdido': 5}]         # otro tiempo
        for p in inventadas:
            llm = LLMFalso([pide('predecir_error', vuelta=8, curva='T1'), dice(''), final([p])])
            r = agente.preguntar('T1 vuelta 8', chat=llm, reintento=False)
            self.assertEqual(len(r['problemas']), 1, p)
            self.assertIn('no viene de las herramientas', r['problemas'][0])

    def test_error_sin_preguntar_al_clasificador(self):
        # historial da el tiempo pero no el error: solo vale sin_dato
        for error, problemas in [('sin_dato', 0), ('frenar_tarde', 1)]:
            llm = LLMFalso([pide('historial', vuelta=8), dice(''),
                            final([{'curva': 'T3', 'error': error, 'tiempo_perdido': 0.228}])])
            r = agente.preguntar('Resume la vuelta 8', chat=llm, reintento=False)
            self.assertEqual(len(r['problemas']), problemas)

    def test_limite_de_pasos(self):
        llm = LLMFalso([pide('historial')] * agente.MAX_PASOS + [final([])])
        r = agente.preguntar('bucle', chat=llm)
        self.assertEqual(len(r['herramientas']), agente.MAX_PASOS)
        self.assertIn('limite', r['problemas'][0])

    def test_json_roto(self):
        r = agente.preguntar('hola', reintento=False,
                             chat=LLMFalso([dice(''), dice('{"resumen": "a')]))
        self.assertIsNone(r['respuesta'])
        self.assertEqual(r['problemas'], ['la respuesta no es JSON valido'])

    def test_herramienta_que_falla(self):
        def rota(vuelta, curva):
            raise RuntimeError('roto')
        agente.predecir_error = rota
        llm = LLMFalso([pide('predecir_error', vuelta=8, curva='T1'), dice(''), final([])])
        r = agente.preguntar('T1 vuelta 8', chat=llm)
        self.assertIn('roto', r['herramientas'][0]['resultado']['motivo'])
        self.assertEqual(len(r['problemas']), 1)

    def test_reintento(self):
        bien = {'curva': 'T1', 'error': 'gas_tarde', 'tiempo_perdido': 0.102}
        mal = dict(bien, tiempo_perdido=5)
        # La segunda es correcta: se queda esa
        llm = LLMFalso([pide('predecir_error', vuelta=8, curva='T1'), final([mal]), final([bien])])
        r = agente.preguntar('T1 vuelta 8', chat=llm)
        self.assertEqual(r['problemas'], [])
        self.assertEqual(r['respuesta']['curvas_peores'], [bien])
        self.assertEqual(len(r['primer_intento']['problemas']), 1)
        self.assertIn('T1 gas_tarde 5', llm.recibido[-1]['messages'][-1]['content'])
        # Si sigue mal no hay un tercer intento, y los problemas se avisan
        llm = LLMFalso([pide('predecir_error', vuelta=8, curva='T1'), final([mal]), final([mal])])
        r = agente.preguntar('T1 vuelta 8', chat=llm)
        self.assertEqual(len(r['problemas']), 1)
        self.assertEqual(llm.respuestas, [])

    def test_few_shot(self):
        con = agente.mensajes_iniciales('hola', True)
        sin = agente.mensajes_iniciales('hola', False)
        self.assertEqual(len(sin), 2)
        self.assertGreater(len(con), 2)
        # Los ejemplos no usan curvas ni vueltas reales
        ejemplos = json.dumps(con[1:-1])
        for curva in agente.CURVAS:
            self.assertNotIn('"%s"' % curva, ejemplos.replace('\\', ''))


@unittest.skipUnless(modelo_descargado(), 'SALTADO: falta el modelo %s en Ollama' % agente.MODELO)
class TestReal(unittest.TestCase):
    def test_curva_de_una_vuelta(self):
        r = agente.preguntar('Que me paso en T4 en la vuelta 14?')
        self.assertEqual(agente.validar(r['respuesta']), [])
        self.assertIn('predecir_error', [ll['nombre'] for ll in r['herramientas']])


if __name__ == '__main__':
    unittest.main()