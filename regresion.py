# Paso 4: regresion del tiempo perdido en cada curva (segundos respecto a la referencia)
# Uso: python regresion.py   (deja metricas, pesos, grafica y modelo en resultados/)

import os

import joblib
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GridSearchCV, KFold
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.tree import DecisionTreeRegressor

import dataset
from dataset import RESULTADOS, SEED, VARIABLES

CV = KFold(n_splits=5, shuffle=True, random_state=SEED)


def modelos():
    # nombre: (modelo, parametros a probar)
    return {
        'lineal': (make_pipeline(StandardScaler(), LinearRegression()), {}),
        'polinomica_2': (make_pipeline(StandardScaler(), PolynomialFeatures(2, include_bias=False),
                                       LinearRegression()), {}),
        'arbol': (DecisionTreeRegressor(random_state=SEED),
                  {'max_depth': [2, 3, 4, 5], 'min_samples_leaf': [3, 5]}),
        'red': (make_pipeline(StandardScaler(), MLPRegressor(max_iter=5000, random_state=SEED)),
                {'mlpregressor__hidden_layer_sizes': [(8,), (16,)],
                 'mlpregressor__alpha': [0.01, 0.1, 1]}),
    }


def entrenar(train, test):
    y_train, y_test = train['d_tiempo'], test['d_tiempo']
    # Base: decir siempre la media de train
    media = [y_train.mean()] * len(test)
    filas = [{'modelo': 'base_media', 'mse_test': mean_squared_error(y_test, media),
              'r2_test': r2_score(y_test, media), 'mae_test': mean_absolute_error(y_test, media)}]
    entrenados = {}
    for nombre, (modelo, parametros) in modelos().items():
        busca = GridSearchCV(modelo, parametros, scoring='neg_mean_squared_error', cv=CV)
        busca.fit(train[VARIABLES], y_train)
        pred = busca.predict(test[VARIABLES])
        entrenados[nombre] = busca.best_estimator_
        filas.append({'modelo': nombre, 'mse_cv_train': -busca.best_score_,
                      'mse_train': mean_squared_error(y_train, busca.predict(train[VARIABLES])),
                      'r2_train': r2_score(y_train, busca.predict(train[VARIABLES])),
                      'mse_test': mean_squared_error(y_test, pred), 'r2_test': r2_score(y_test, pred),
                      'mae_test': mean_absolute_error(y_test, pred),
                      'parametros': str(busca.best_params_)})
    return pd.DataFrame(filas), entrenados


def main():
    os.makedirs(RESULTADOS, exist_ok=True)
    # Mismo reparto que en clasificacion; despues se quitan los 2 trompos
    train, test = dataset.repartir(dataset.cargar())
    train, test = train[~train['trompo']], test[~test['trompo']]
    print('train:', len(train), ' test:', len(test))

    metricas, entrenados = entrenar(train, test)
    metricas.round(4).to_csv(os.path.join(RESULTADOS, 'regresion_metricas.csv'), index=False)
    print(metricas.round(4).to_string(index=False))

    # Pesos de la lineal: segundos que cambia el tiempo por cada desviacion tipica de la variable
    lineal = entrenados['lineal']
    pesos = pd.DataFrame({'variable': VARIABLES, 'peso_escalado': lineal[-1].coef_,
                          'segundos_por_unidad': lineal[-1].coef_ / lineal[0].scale_})
    pesos.round(5).to_csv(os.path.join(RESULTADOS, 'regresion_pesos.csv'), index=False)
    print(pesos.round(4).to_string(index=False))

    # El mejor se elige con la validacion cruzada, no con el test
    mejor = metricas.loc[metricas['mse_cv_train'].idxmin(), 'modelo']
    print('Elegido:', mejor)
    joblib.dump({'modelo': entrenados[mejor], 'columnas': VARIABLES},
                os.path.join(RESULTADOS, 'regresor.joblib'))

    plt.figure(figsize=(6, 6))
    plt.scatter(test['d_tiempo'], entrenados[mejor].predict(test[VARIABLES]))
    limites = [test['d_tiempo'].min(), test['d_tiempo'].max()]
    plt.plot(limites, limites, color='gray', linestyle='--')
    plt.xlabel('tiempo perdido real (s)')
    plt.ylabel('tiempo perdido predicho (s)')
    plt.title('Test: ' + mejor)
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTADOS, 'regresion_test.png'))
    plt.close()


if __name__ == '__main__':
    main()
