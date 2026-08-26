# requirements.md — Fase 0: Fixture de referencia

> Fase 0 del roadmap de `aws_demo` (ver `../roadmap.md`). Se apoya en
> `../mission.md` (alcance v1 completo, modelo oficial) y `../tech-stack.md`
> (runtime, dependencias). Decisiones marcadas con quien las tomo.

## Contexto

Antes de portar nada a formato AWS (Fases 1-9), necesitamos una fixture
congelada del `global_json_response` completo que produce `to-integrate` hoy
— es el "punto cero" contra el que se compara cada fase futura para verificar
paridad de funcionalidad (criterio de exito de `mission.md`).

## Alcance

- **Entrada**: 2 archivos `.bin`, copiados a `aws_demo/tests/fixtures/data/`
  (ver "Origen fisico de los .bin" abajo para el detalle completo). Se
  originaron en
  `model-fvc-sad/src/fvc_auto_segmenter_module/data/FVC_bin_testing/` (el
  unico lugar donde existe ese set de prueba), pero la fixture no depende en
  tiempo de ejecucion de ningun archivo de `model-fvc-sad/` ni de
  `to-integrate/` — vive autocontenida dentro de `aws_demo/`, que es donde
  corresponde que viva un artefacto propio de esta fase (ni `to-integrate/`
  ni `model-fvc-sad/` se tocan, ni siquiera con datos).
- **Candidatos finales** (confirmados en Grupo 1, Tarea 1.2 del plan — ver
  "Sustitucion registrada" abajo para el detalle de por que cambiaron
  respecto a los candidatos iniciales):
  - `rl_meas_dsp_20260317_154559_3f87.bin`
  - `rl_meas_dsp_20260317_164248_3f87.bin`
  - Regla de sustitucion aplicada: si alguno no pasa `is_optimal` (quality
    check de `get_fvc_segment_from_acc`) o produce menos de 3 ciclos validos
    para `experimental_features`, se reemplaza por el siguiente disponible
    en la misma carpeta (por proximidad cronologica al candidato original),
    y el cambio se documenta en este archivo.
- **Pipeline a ejecutar por cada bin** (equivalente a `to-integrate/main.py`,
  sin importarlo literalmente — ver "Entregables"):
  `read_bin_file` -> `detrend_acoustic_bands` -> `extract_fvc_features` ->
  modelo `best_model_FVC_only.pkl` -> `acc_perpendicular_projection` +
  `get_fvc_segment_from_acc` -> `breath_phase_report` ->
  `experimental_features` -> ensamblar `global_json_response`.
- **Demografia del paciente**: se usan los valores ya hardcodeados en
  `to-integrate/main.py` (`demo_height_cm=187`, `demo_weight_kg=84`),
  iguales para ambos bins. Decision del usuario: "usa los que tenemos en
  cualquiera de los dos" (los de `to-integrate` o los defaults `170/70` de
  `model-fvc-sad`) — se elige `to-integrate` porque esta fase reproduce ese
  script tal cual, sin AWS/DynamoDB de por medio todavia.
  - **Consecuencia explicita**: esto expone que `aws_demo` todavia no tiene
    forma de leer demografia real. Se agrego una tarea explicita para portar
    `get_patient_demographics()` en `../roadmap.md`, Fase 7 (ver ese
    archivo) — no es trabajo de esta fase, solo queda registrado ahi para no
    perderse.
- **Modelo**: `best_model_FVC_only.pkl` (decidido en `mission.md`), leido
  desde `model-fvc-sad/data/` sin modificar `model-fvc-sad/`.

## Fuera de alcance de esta fase

- No se toca `to-integrate/` ni `model-fvc-sad/` — solo lectura, sin
  excepciones. Los `.bin` de la fixture viven en
  `aws_demo/tests/fixtures/data/`, nunca dentro de esas dos carpetas de
  referencia.
- No hay AWS todavia (sin S3/DynamoDB/SNS) — eso empieza en la Fase 7.
- No se decide el formato final de como `breath_phase_report`/
  `experimental_features` se guardan en DynamoDB — eso es Fase 7.
- No se generan fixtures para mas de 2 bins en esta fase.

## Entregables

- **Script generador** (no es `to-integrate/main.py` copiado ni importado
  directamente — ese archivo tiene paths absolutos de la maquina de otro
  desarrollador y no es reusable como funcion). Vive dentro de `aws_demo/`
  (p. ej. `aws_demo/tests/fixtures/generate_fixture.py`) e importa los
  modulos de `to-integrate/src/` por path relativo, sin copiarlos ni
  modificarlos — leer, no portar (portar el codigo es trabajo de las Fases
  2-6, no de esta).
- **2 archivos JSON de fixture**, uno por bin, bajo
  `aws_demo/tests/fixtures/`, serializados igual que `to-integrate/main.py`
  (mismo `_json_default` para tipos numpy).
- Un **README corto** en `aws_demo/tests/fixtures/` explicando de que bin y
  con que demografia/modelo se genero cada fixture, y como regenerarla.

## Decisiones tomadas (registro)

| Decision | Eleccion | Quien / cuando |
|---|---|---|
| Fuente de los `.bin` | Copiados a `aws_demo/tests/fixtures/data/` (originados en `model-fvc-sad/.../FVC_bin_testing/`, ver "Origen fisico de los .bin"); nunca leidos de `model-fvc-sad/` ni de `to-integrate/` en tiempo de ejecucion | Usuario, 2026-08-11 (ruta corregida 2026-08-12 tras reestructura del repo) |
| Numero de bins | 2 | Usuario, 2026-08-11 (via roadmap "1-2") |
| Demografia | Hardcodeada de `to-integrate/main.py` (187cm/84kg) | Usuario, 2026-08-11 |
| Modelo | `best_model_FVC_only.pkl` | Ya fijado en `mission.md` |
| Runtime para correr el script generador | Python 3.10 (alineado con `tech-stack.md`) | Inferido, no requiere AWS/Docker para esta fase |
| Manejo del feature dataframe antes de predecir | Patron de `model-fvc-sad/lambda_handler.py` (drop de 1 columna + `reindex` contra `model.feature_names_in_`), NO el drop de 2 columnas sin reindex de `to-integrate/main.py` | Usuario, 2026-08-11 (ver "Desviacion deliberada — manejo del feature dataframe" abajo) |
| Corte de respiracion normal (`to-integrate/main.py` L65-66, `experimental_features`) | 25s (antes 10s), alineado con las muestras futuras que se capturaran con 25s de duracion | Equipo tecnico, 2026-08-12 (ver "Desviacion deliberada — separacion interna de respiracion normal" abajo). Este parametro no afecta la fixture congelada porque `generate_fixture.py` no adopta este corte (sigue llamando a `breath_phase_report`/`experimental_features` con la señal completa, sin truncar) — independientemente de si el valor es 10s o 25s. |

## Pendientes / decisiones abiertas

- ~~Confirmar si los 2 bins candidatos pasan el quality check al
  ejecutarse (Tarea 1 del plan)~~ — resuelto, ver "Sustitucion registrada"
  abajo. No quedan pendientes de esta fase.

## Sustitucion registrada — candidatos originales no pasaron `is_optimal` (Grupo 1, Tarea 1.2)

Se corrio `read_bin_file` + `get_fvc_segment_from_acc` (mismos parametros
que `to-integrate/main.py`: `high_cutoff=2.4` si `fs<10` sino `3.0`,
`expand_secs=None`) sobre los 20 `.bin` de
`model-fvc-sad/src/fvc_auto_segmenter_module/data/FVC_bin_testing/` (ver
excepcion de origen fisico arriba). Resultado:

- `rl_meas_dsp_20260317_151526_3f87.bin` (primero cronologicamente):
  **`is_optimal=False`** (`confidence_label="Very Poor"`). Se sustituyo por
  el siguiente disponible mas cercano cronologicamente que si pasa:
  **`rl_meas_dsp_20260317_154559_3f87.bin`** (`is_optimal=True`,
  `confidence_label="Good"`, segmento FastExhale en `[10.70s, 19.40s]`).
  Los 2 archivos intermedios (`152124`, `152342`) tambien fallaron
  `is_optimal`.
- `rl_meas_dsp_20260317_170355_3f87_1.bin` (ultimo cronologicamente):
  **`is_optimal=False`** (`confidence_label="Very Poor"`). No hay ningun
  bin posterior en la carpeta, asi que "el siguiente disponible" se busco
  hacia atras cronologicamente hasta encontrar uno que pasa:
  **`rl_meas_dsp_20260317_164248_3f87.bin`** (`is_optimal=True`,
  `confidence_label="Excellent"`, segmento FastExhale en
  `[12.00s, 25.20s]`). Los 3 archivos intermedios (`165959`, `165703_1`,
  `165201`) tambien fallaron `is_optimal`.
  - Nota: este bin genera el aviso `"Pocos picos detectados, usando
    maximos globales"` durante la deteccion de picos — no es un error, ver
    `validation.md` Nivel 1 (`fallback_constant_freq`).
- `rl_meas_dsp_20260317_154559_3f87_1.bin` y
  `rl_meas_dsp_20260317_164248_3f87_1.bin` son copias byte-identicas
  (`md5` igual) de sus contrapartes sin sufijo `_1` — se uso la version sin
  sufijo por simplicidad, sin diferencia de contenido.
- **Chequeo de "menos de 3 ciclos validos para `experimental_features`"
  (segunda parte de la regla de sustitucion) — resuelto en Grupo 2, Tarea
  2.2**: al correr `experimental_features()` sobre los 2 bins finales,
  `rl_meas_dsp_20260317_164248_3f87.bin` dio `n_valid_cycles=0` (de
  `n_periodic_cycles=0`), disparando el caso documentado en `validation.md`
  Nivel 1 (clave `error` en vez de fallar en silencio):
  `{"cycle_mask": {"mode": "valid_cycles", "n_periodic_cycles": 0,
  "n_valid_cycles": 0, "frac_valid_time": 0.0}, "error": "fewer than 3
  valid cycles (0) — no feature computed"}`. Tecnicamente cumple el
  criterio de sustitucion, pero **decision del usuario, 2026-08-11: se
  acepta este bin tal cual**, sin buscar otro sustituto — el caso de 0
  ciclos validos se documenta como cobertura deliberada de la fixture (dos
  bins finales, uno con `experimental_features` completo
  —`rl_meas_dsp_20260317_154559_3f87.bin`, `n_valid_cycles=5/8`,
  `ffrac_hi=0.608`, `plv=0.208`, `harB_correlation_std=0.109`— y otro que
  ejercita el path de `error` de `validation.md` Nivel 1). No se sustituye
  `164248`.
- El escaneo de los 20 `.bin` se hizo contra la carpeta de `model-fvc-sad`
  (unico lugar donde existe el set completo de prueba); una vez elegidos los
  2 finales, se copiaron a `aws_demo/tests/fixtures/data/` (ver "Origen
  fisico de los .bin" abajo) para que la fixture no dependa de
  `model-fvc-sad/` ni de `to-integrate/` en tiempo de ejecucion.

## Desviacion deliberada — manejo del feature dataframe antes de predecir (Grupo 2, Tarea 2.1)

`to-integrate/main.py` construye el dataframe de features asi (L38-40):

```python
X = pd.DataFrame([{**patient_demo, **features}])
X = X.drop(columns=['FVC_mic0_raw_FastExhale_Mango_confidence_label', 'FVC_segment_duration_p2'])
```

y predice con ese `X` directamente, sin `reindex`. Este generador **no**
reproduce esas 2 lineas al pie de la letra — usa en cambio el patron de
`model-fvc-sad/lambda_handler.py` (L153-155):

```python
X = pd.DataFrame([{**patient_demo, **features}])
X = X.drop(columns=["FVC_mic0_raw_FastExhale_Mango_confidence_label"], errors="ignore")
X = X.reindex(columns=model.feature_names_in_)
```

**Por que es una desviacion y no un error**: `main.py` fue escrito contra
`rf_best_model_FVC_only.pkl` (modelo distinto, descartado por decision de
`mission.md`). La fixture usa el modelo oficial, `best_model_FVC_only.pkl`.
Evidencia verificada en vivo contra ese `.pkl` (2026-08-11):

```
type(model): <class 'imblearn.pipeline.Pipeline'>
len(model.feature_names_in_): 313
'FVC_segment_duration_p2' in feats: True
'FVC_mic0_raw_FastExhale_Mango_confidence_label' in feats: False
index of 'FVC_segment_duration_p2' in feature_names_in_: 2
```

El modelo oficial **si** espera `FVC_segment_duration_p2` como feature
(indice 2 de 313) y **no** espera
`FVC_mic0_raw_FastExhale_Mango_confidence_label`. Aplicarle el drop de 2
columnas de `main.py` le quitaria una feature real que necesita — seria
fidelidad literal al script equivocado, no fidelidad a la funcionalidad de
`to-integrate` contra el modelo que realmente se va a portar. Aprobado por
el usuario, 2026-08-11, tras ver esta evidencia impresa directamente desde
el `.pkl` (no solo referenciada).

## Desviacion deliberada — separacion interna de respiracion normal en el algoritmo de ciclos (2026-08-12)

El algoritmo de deteccion de ciclos de `experimental_features` (rama
`cycle_mask="valid_cycles"` -> `build_cycle_mask` / `valid_cycles` en
`breath_phase_core.py`) ya existe en `to-integrate` y **no requirio codigo
nuevo**. El usuario lo modifico con **2 lineas**, verificadas directamente
en `to-integrate/main.py` (ya visible en el repo, no fuera de el):

```python
# L65-66, to-integrate/main.py
breath_phase_analysis = breath_phase_report(acc[1:int(25*fs), :], internal_mic_detrended[:int(25*fs), :], fs)
experimental_features_results = experimental_features(acc[1:int(25*fs), :], internal_mic_detrended[:int(25*fs), :], fs)
```

En vez de pasar la señal completa (`acc[1:, :]`, `internal_mic_detrended`
entero — el original), se restringen ambas a los primeros 25 segundos de
la grabacion, asumidos como respiracion normal previa a la maniobra FVC.
El offset `acc[1:...]` (vs. `internal_mic_detrended[:...]` desde el
indice 0) no es un ajuste nuevo — ya existia en el original y compensa que
el hardware propietario entrega el acelerometro con una muestra mas que el
microfono; **no es un bug**, es como se emparejan ambas señales siempre.

**Por que se registra como desviacion deliberada**: si una fase futura
compara el codigo portado contra un `to-integrate` sin esta modificacion y
encuentra esta diferencia de comportamiento, no debe leerse como un bug de
portado — es un cambio intencional, documentado aqui con fecha
(2026-08-12).

**Alcance de la desviacion**: acotado a como `experimental_features`
segmenta la señal para contar `n_periodic_cycles`/`n_valid_cycles`. No
afecta `read_bin_file`, `detrend_acoustic_bands`, `extract_fvc_features`,
el modelo SAD, ni el mapa de fase / tasa respiratoria de
`breath_phase_report`.

**Parametro**: el corte se define en 25s (antes 10s) — ver tabla de
"Decisiones tomadas" arriba.

**`generate_fixture.py` NO adopta este corte** — sigue llamando a
`breath_phase_report`/`experimental_features` con la señal completa
(comportamiento pre-modificacion). Esto es deliberado, por 2 razones: (1)
el alcance de esta fase (`requirements.md`, "Pipeline a ejecutar") nunca
incluyo este cambio, y (2) al probar el corte de 25s directamente contra
los 2 bins finales (2026-08-12, sin persistir nada) se observo que cambia
los resultados de forma no trivial, ver "Bloqueo de datos" abajo — no es
un simple no-op que se pueda adoptar sin una decision aparte sobre que
significa la fixture congelada en ese caso.

## Bloqueo de datos — rama de ciclos de `experimental_features` sin respiracion normal real (2026-08-12)

Los 2 bins finales de esta fixture
(`rl_meas_dsp_20260317_154559_3f87.bin`, `rl_meas_dsp_20260317_164248_3f87.bin`)
son grabaciones de **maniobra FVC pura**: inhalacion profunda, exhalacion
forzada, pausa — sin una seccion real de respiracion normal/en reposo.

La fixture congelada usa el algoritmo **original** (señal completa, sin el
corte de 25s — ver "Desviacion deliberada" arriba). Con ese algoritmo:

- `rl_meas_dsp_20260317_164248_3f87.bin` (37.2s totales): `n_valid_cycles=0`
  — ejercita el path de `error` documentado en `validation.md` Nivel 1.
- `rl_meas_dsp_20260317_154559_3f87.bin` (32.9s totales): `n_valid_cycles=5`
  — con `ffrac_hi`/`plv`/`harB_correlation_std` reales, pero calculados
  sobre variacion dentro de la propia maniobra FVC, no sobre una seccion
  de respiracion normal separada.

**Se probo tambien el algoritmo con el corte de 25s** (`to-integrate/main.py`
actual) contra los mismos 2 bins, sin persistir nada, solo para informar
esta decision. El resultado **no es identico** al original y tampoco da
"0 ciclos" de forma consistente:

- `154559` truncado a 25s: `n_valid_cycles=2` (baja de 5 a 2 — cae al path
  de `error`, cambia respecto al original).
- `164248` truncado a 25s: `n_periodic_cycles=4`, `n_valid_cycles=4` (sube
  de 0 a 4, por encima del umbral de 3) y al intentar calcular
  `ffrac_hi`/`plv`/`harB_correlation_std` se obtiene
  `ValueError: operands could not be broadcast together with shapes (250,) (249,)`
  — `acc[1:int(25*fs), :]` da 249 muestras, `internal_mic_detrended[:int(25*fs), :]`
  da 250. El offset de 1 muestra que empareja acc/mic en el original (ver
  "Desviacion deliberada" arriba) deja de cuadrar cuando ambos arrays se
  truncan con el mismo limite superior sin compensar ese offset.

**Conclusion**: el bloqueo tiene dos partes, no una sola:

1. **Bloqueo de datos** (el original, ya conocido): ninguno de los 2 bins
   tiene una seccion real de respiracion en reposo, asi que aunque se
   adoptara el corte de 25s, no habria una seccion de "respiracion normal"
   real que aislar — los 25s todavia caen dentro de la ventana de la
   maniobra FVC en ambos bins (duraciones totales de 32.9s/37.2s).
2. **El corte de 25s no esta ejercitado en la fixture congelada** —
   `generate_fixture.py` no lo adopta (ver "Desviacion deliberada"), y
   probarlo directo revela resultados distintos entre bins (uno baja bajo
   el umbral, el otro sube por encima y expone el desface de 1 muestra
   entre acc/mic al truncar). Adoptar este corte en la fixture requeriria
   una decision aparte sobre como truncar `acc`/`mic` de forma consistente,
   fuera del alcance de esta fase.

No se puede validar por paridad la rama de ciclos sobre respiracion normal
con la fixture actual, por ninguna de las 2 razones. Ver `validation.md`
para como esto se refleja en la validacion de la fixture (paridad de
`experimental_features` dividida en dos sub-checks).

**Resuelto parcialmente (2026-08-12, roadmap Fase 11)** — con `.bin` nuevos
del usuario, corridos localmente via `aws_demo/tests/local_integration_check.py`
(fuera de esta fixture, no la reemplaza): 2 de 3 `.bin` nuevos
(`rl_meas_dsp_20260812_114226_dc84.bin`, `rl_meas_dsp_20260812_114418_dc84.bin`)
**si tienen una seccion real de respiracion en reposo** — a diferencia de
los 2 bins de esta fixture, su `exhalation_segment_seconds` cae en
`[32.5s, 39.1s]` y `[30.8s, 39.3s]` respectivamente, es decir, la maniobra
FVC pasa **despues** del corte de 25s, no dentro de el. Resultado con el
corte de 25s ya aplicado (ver "Desviacion deliberada" arriba para el fix
del desface de 1 muestra):

- `..._114226_dc84.bin`: `n_periodic_cycles=5`, `n_valid_cycles=5` (**todos**
  los ciclos periodicos detectados son validos), `ffrac_hi=0.415`,
  `plv=0.251`, `harB_correlation_std=0.061`, tasa respiratoria media
  ~15.4 bpm (fisiologicamente plausible).
- `..._114418_dc84.bin`: `n_periodic_cycles=5`, `n_valid_cycles=5`,
  `ffrac_hi=0.360`, `plv=0.582`, `harB_correlation_std=0.063`, ~16.4 bpm.

El tercer `.bin` nuevo (`rl_meas_dsp_20260812_114010_dc84.bin`) fallo antes
de llegar a esta rama: `get_fvc_segment_from_acc` detecto un segmento
`FastExhale` de solo 0.20s (2 muestras) — señal de mala calidad ("Pocos
picos detectados" x2) — y `extract_fvc_features` fallo internamente
(`The signal has fewer elements than k`), devolviendo `[]` en vez de un
dict de features (comportamiento de error ya existente en
`to-integrate/src/extract_fvc_features.py`, no nuevo). En el handler real
esto se traduce en el codigo de error `5011` (fallo controlado), no en un
crash.

**Que sigue pendiente**: esto **no** reemplaza ni regenera la fixture
congelada de esta fase (que sigue siendo los 2 bins de maniobra FVC pura,
sin el corte de 25s) — es evidencia corrida por fuera, con
`local_integration_check.py`, de que el corte de 25s si funciona como se
espera cuando el `.bin` realmente trae una seccion de respiracion en
reposo antes de la maniobra. Si en el futuro se decide congelar una
fixture nueva (o extender esta) usando estos `.bin` con el corte de 25s
adoptado, es una decision aparte — ver `roadmap.md`, Fase 11.

## Origen fisico de los .bin y ubicacion final (Grupo 1, Tarea 1.1)

Los 2 `.bin` candidatos solo existen fisicamente en
`model-fvc-sad/src/fvc_auto_segmenter_module/data/FVC_bin_testing/` — ni
`to-integrate/` ni ninguna otra carpeta de este repo trae ese set de
prueba.

**Resolucion (usuario, 2026-08-11; ruta final corregida 2026-08-12)**: en
vez de dejar la fixture dependiendo en tiempo de ejecucion de la carpeta de
`model-fvc-sad` (usada solo para *escanear* los 20 `.bin` disponibles y
decidir los 2 finales, ver "Sustitucion registrada" abajo), se copiaron los
**2 `.bin` finales** a **`aws_demo/tests/fixtures/data/`** — dentro de
`aws_demo`, que es donde vive el resto del artefacto de esta fixture
(script generador, JSON congelados), no dentro de `to-integrate/` ni de
`model-fvc-sad/`:

- `aws_demo/tests/fixtures/data/rl_meas_dsp_20260317_154559_3f87.bin`
- `aws_demo/tests/fixtures/data/rl_meas_dsp_20260317_164248_3f87.bin`

Verificados byte-identicos (`md5`) a su origen en
`model-fvc-sad/src/fvc_auto_segmenter_module/data/FVC_bin_testing/`. Esto
deja a la fixture completamente autocontenida dentro de `aws_demo/`: no
hace falta leer nada de `model-fvc-sad/` ni de `to-integrate/` en tiempo de
ejecucion, y **ninguna de las dos carpetas de referencia se toca** —
la regla de `mission.md` ("no se toca `to-integrate/` ni `model-fvc-sad/`")
se cumple sin excepciones.
