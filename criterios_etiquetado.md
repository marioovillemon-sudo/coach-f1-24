# Criterios de etiquetado

Version 2 (despues del ensayo con 21 curvas de Austria). Umbrales orientativos.

Siempre se compara esta vuelta (azul) con la mejor valida de esa curva (gris) entre TODAS las sesiones del circuito (`referencia.py`).
`dif` es la tercera columna de la consola: esta - mejor.

| Tecla | Etiqueta | Que miro en las graficas | Umbral orientativo |
|---|---|---|---|
| 0 | `ok` | Las lineas azul y gris van casi juntas | `tiempo_curva` dif menor de +0.05 s |
| 1 | `frenar_tarde` | Freno: el azul sube mas a la derecha. Velocidad: el azul llega mas alto a la curva y luego suele caer mas | `punto_frenada` dif mayor de +10 m |
| 2 | `frenar_pronto` | Freno: el azul sube mas a la izquierda. Velocidad: el azul cae antes y llega mas lento a la curva | `punto_frenada` dif menor de -3 m, `vel_entrada` dif menor de -5 km/h y `tiempo_curva` dif mayor de +0.05 s (**) |
| 3 | `gas_tarde` | Acelerador: el azul llega a 1 mas a la derecha. Velocidad: sale mas lento | `punto_gas` dif mayor de +15 m |
| 4 | `entrar_pasado` | Frena en el sitio normal, pero entra mas rapido. Volante: mas giro o correcciones. Velocidad: la minima baja mas | `punto_frenada` entre -10 y +10 m, `vel_entrada` dif mayor de +10 km/h y `vel_minima` dif menor de -5 km/h (*) |
| 5 | `otro` | Pierde tiempo, pero no encaja en ninguna (trompo, trafico, trazada...) | `tiempo_curva` dif de +0.05 s o mas y nada de lo anterior |

(*) Propuesta de partida: estos umbrales no estaban acordados y en el ensayo no salio ningun caso.

(**) Ajustado con solo 21 curvas (14 sin contar las que eran la mejor). Pendiente de revisar con mas datos.

## Orden para decidir
1. Pierde menos de 0.05 s: `ok`, aunque algun punto se salga del umbral.
2. Pierde 0.05 s o mas y solo cumple un error: esa etiqueta.
3. Cumple varios: la causa, que suele ser lo primero que pasa en la curva. Por ejemplo, si frena tarde y por eso da gas tarde, es `frenar_tarde`.
4. No cumple ninguno: `otro`.
5. No lo veo claro: `s` (saltar) y la reviso al final.

## Propuesta automatica
- El etiquetador propone una etiqueta con esta tabla y este orden. Si cumple varios errores propone el que pasa antes: frenada, entrada, gas.
- Enter la acepta y un numero la cambia. Si propone `otro`, Enter no vale: hay que mirar la grafica y elegir.
- Las primeras 40 (al azar, seed 42) van a ciegas: no se ve la propuesta, pero se guarda.
- Si cambio un umbral aqui, hay que cambiarlo tambien al principio de `etiquetador.py`.

## Casos especiales
- **La curva de referencia** se compara consigo misma: todo sale 0 y es `ok`. Es una por curva en total, no una por sesion.
- **Curva (INVALIDA)**: se etiqueta igual, por como esta hecha. Si va mas rapida que la mejor por salirse de pista, `otro`.
- **Sin punto de frenada** (`nan`): no ha frenado. Decidir mirando velocidad y acelerador.

## Al etiquetar
- Los umbrales ayudan, pero decide la grafica. Si solo se aplicaran los numeros, el modelo aprenderia a copiar esta tabla y no mi criterio.
- Apuntar las curvas dudosas y por que: sirven para ajustar los umbrales.
- Si cambia un umbral despues del ensayo, revisar tambien las 21 ya etiquetadas, para que todas sigan el mismo criterio.

## Cambios de umbrales
- v1: frenada +-10 m, gas +15 m, ok si pierde menos de 0.05 s.
- v2: `frenar_pronto` pasa de 10 m antes a: mas de 3 m antes, entrar mas de 5 km/h mas lento y perder mas de 0.05 s. Motivo: en el ensayo etiquete 6 curvas como `frenar_pronto` frenando solo 3-7 m antes, siempre entrando mas lento y perdiendo tiempo. Ajustado con 21 curvas: lo revisare con mas datos.
