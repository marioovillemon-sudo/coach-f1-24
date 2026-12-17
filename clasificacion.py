# Paso 4: clasificador del error en cada curva
# Uso: python clasificacion.py   (deja metricas, graficas y modelo en resultados/)

import os

import joblib
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,
                             classification_report, f1_score)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, plot_tree

import dataset
from dataset import RESULTADOS, SEED, VARIABLES

CLASES = ['ok', 'frenar_tarde', 'frenar_pronto', 'gas_tarde', 'otro']
CV = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)


def modelos():
    # nombre: (modelo, parametros a probar)
    # class_weight balanced: las clases con pocos casos cuentan mas
    return {
        'logistica': (make_pipeline(StandardScaler(),
                                    LogisticRegression(class_weight='balanced', max_iter=5000)),
                      # alpha = 1/C: es el nombre nuevo de C en scikit-learn
                      {'logisticregression__alpha': [0.1, 1, 10]}),
        'arbol': (DecisionTreeClassifier(class_weight='balanced', random_state=SEED),
                  {'max_depth': [3, 4, 5, 6], 'min_samples_leaf': [3, 5]}),
        'red': (make_pipeline(StandardScaler(), MLPClassifier(max_iter=5000, random_state=SEED)),
                {'mlpclassifier__hidden_layer_sizes': [(8,), (16,)],
                 'mlpclassifier__alpha': [0.01, 0.1, 1]}),
    }


def medir(real, predicho):
    return {'accuracy': accuracy_score(real, predicho),
            'f1_macro': f1_score(real, predicho, labels=CLASES, average='macro', zero_division=0)}


def entrenar(train, test):
    # Elige parametros con validacion cruzada en train y mide una vez en test
    filas, informes, entrenados = [], [], {}

    # Bases: la clase mas frecuente y los umbrales
    mayoria = train['clase'].mode()[0]
    for nombre, pred in [('base_mayoria', [mayoria] * len(test)), ('base_umbrales', test['regla'])]:
        filas.append({'modelo': nombre, 'con_tiempo': '-', **medir(test['clase'], pred)})
        informes.append(informe(nombre, test['clase'], pred))

    for con_tiempo in [False, True]:
        columnas = VARIABLES + (['d_tiempo'] if con_tiempo else [])
        for nombre, (modelo, parametros) in modelos().items():
            busca = GridSearchCV(modelo, parametros, scoring='f1_macro', cv=CV)
            busca.fit(train[columnas], train['clase'])
            pred = busca.predict(test[columnas])
            clave = nombre + ('_con_tiempo' if con_tiempo else '')
            entrenados[clave] = (busca.best_estimator_, columnas)
            filas.append({'modelo': nombre, 'con_tiempo': con_tiempo,
                          'f1_cv_train': busca.best_score_,
                          'accuracy_train': accuracy_score(train['clase'], busca.predict(train[columnas])),
                          **medir(test['clase'], pred), 'parametros': str(busca.best_params_)})
            informes.append(informe(clave, test['clase'], pred))
    return pd.DataFrame(filas), pd.concat(informes), entrenados


def informe(nombre, real, pred):
    # Precision, recall y F1 de cada clase
    rep = classification_report(real, pred, labels=CLASES, output_dict=True, zero_division=0)
    tabla = pd.DataFrame(rep).T.loc[CLASES].reset_index(names='clase')
    tabla.insert(0, 'modelo', nombre)
    return tabla


def analisis_ciegas(modelo, columnas, datos):
    # Cada curva la predice un modelo que no la ha visto (validacion cruzada)
    pred = cross_val_predict(clone(modelo), datos[columnas], datos['clase'], cv=CV)
    filas = []
    for grupo, mascara in [('a ciegas', datos['a_ciegas'] == 1),
                           ('viendo la propuesta', datos['a_ciegas'] == 0)]:
        for nombre, p in [('modelo', pd.Series(pred, index=datos.index)), ('umbrales', datos['regla'])]:
            filas.append({'grupo': grupo, 'quien': nombre, 'curvas': mascara.sum(),
                          **medir(datos['clase'][mascara], p[mascara])})
    return pd.DataFrame(filas)


def predecir_quitando(modelo, columnas, datos, quitar):
    # Validacion cruzada en la que las curvas de quitar no se usan para entrenar
    pred = pd.Series(index=datos.index, dtype=object)
    for i_train, i_test in CV.split(datos, datos['clase']):
        train = datos.iloc[i_train]
        train = train[~quitar[train.index]]
        m = clone(modelo).fit(train[columnas], train['clase'])
        pred.iloc[i_test] = m.predict(datos.iloc[i_test][columnas])
    return pred


def analisis_sin_41(modelo, columnas, datos):
    # Entrenar con todo, sin las 41 con propuesta otro vista, y sin 41 al azar (control)
    # Se mide siempre en las mismas curvas: las demas, y solo las de a ciegas
    resto = ~datos['vista_otro']
    ciegas = datos['a_ciegas'] == 1
    n = datos['vista_otro'].sum()
    filas = []

    def apuntar(nombre, pred):
        filas.append({'entrenado': nombre,
                      **{k + '_resto': v for k, v in medir(datos['clase'][resto], pred[resto]).items()},
                      **{k + '_ciegas': v for k, v in medir(datos['clase'][ciegas], pred[ciegas]).items()}})

    nada = pd.Series(False, index=datos.index)
    apuntar('con todo', predecir_quitando(modelo, columnas, datos, nada))
    apuntar('sin las %d' % n, predecir_quitando(modelo, columnas, datos, datos['vista_otro']))
    for k in range(10):
        azar = datos.sample(n=n, random_state=k).index
        apuntar('azar', predecir_quitando(modelo, columnas, datos, pd.Series(datos.index.isin(azar), index=datos.index)))
    tabla = pd.DataFrame(filas)
    control = tabla[tabla['entrenado'] == 'azar'].drop(columns='entrenado')
    final = tabla[tabla['entrenado'] != 'azar'].copy()
    # El control se repite 10 veces: media, peor y mejor
    for nombre, valores in [('media', control.mean()), ('peor', control.min()), ('mejor', control.max())]:
        final.loc[len(final)] = {'entrenado': 'sin %d al azar (%s de 10)' % (n, nombre), **valores}
    return final


def main():
    os.makedirs(RESULTADOS, exist_ok=True)
    datos = dataset.cargar()
    train, test = dataset.repartir(datos)
    metricas, por_clase, entrenados = entrenar(train, test)
    metricas.round(3).to_csv(os.path.join(RESULTADOS, 'clasificacion_metricas.csv'), index=False)
    por_clase.round(3).to_csv(os.path.join(RESULTADOS, 'clasificacion_por_clase.csv'), index=False)
    print(metricas.round(3).to_string(index=False))

    # El mejor se elige con la validacion cruzada, no con el test
    fila = metricas.loc[metricas['f1_cv_train'].idxmax()]
    clave = fila['modelo'] + ('_con_tiempo' if fila['con_tiempo'] else '')
    modelo, columnas = entrenados[clave]
    print('\nElegido:', clave)
    print(por_clase[por_clase['modelo'] == clave].round(2).to_string(index=False))
    joblib.dump({'modelo': modelo, 'columnas': columnas}, os.path.join(RESULTADOS, 'clasificador.joblib'))

    for nombre, pred in [(clave, modelo.predict(test[columnas])), ('base_umbrales', test['regla'])]:
        ConfusionMatrixDisplay.from_predictions(test['clase'], pred, labels=CLASES,
                                                xticks_rotation=30, cmap='Blues', colorbar=False)
        plt.title('Test: ' + nombre)
        plt.tight_layout()
        plt.savefig(os.path.join(RESULTADOS, 'confusion_%s.png' % nombre))
        plt.close()

    # Arbol y pesos de la logistica, para poder explicarlos
    arbol, cols = entrenados['arbol']
    plt.figure(figsize=(20, 10))
    plot_tree(arbol, feature_names=cols, class_names=list(arbol.classes_), filled=True, fontsize=7)
    plt.savefig(os.path.join(RESULTADOS, 'arbol_clasificacion.png'))
    plt.close()
    logistica, cols = entrenados['logistica']
    pesos = pd.DataFrame(logistica[-1].coef_, index=logistica[-1].classes_, columns=cols)
    pesos.round(3).to_csv(os.path.join(RESULTADOS, 'logistica_pesos.csv'))

    ciegas = analisis_ciegas(modelo, columnas, datos)
    ciegas.round(3).to_csv(os.path.join(RESULTADOS, 'analisis_ciegas.csv'), index=False)
    print('\nA ciegas y viendo la propuesta (validacion cruzada)')
    print(ciegas.round(3).to_string(index=False))

    sin41 = analisis_sin_41(modelo, columnas, datos)
    sin41.round(3).to_csv(os.path.join(RESULTADOS, 'analisis_sin_41.csv'), index=False)
    print('\nSesgo de la propuesta otro (validacion cruzada)')
    print(sin41.round(3).to_string(index=False))


if __name__ == '__main__':
    main()
