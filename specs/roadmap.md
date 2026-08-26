# roadmap.md — aws_demo

> Fases MUY pequenas, cada una con una salida verificable antes de pasar a
> la siguiente. El orden va de "sin AWS, sin riesgo" hacia "con AWS,
> contenerizado". No se toca `to-integrate/` ni `model-fvc-sad/` en ninguna
> fase — solo se lee de ahi. Sin excepciones vigentes a esta regla (ver
> `mission.md`).

## Fase 0 — Fixture de referencia — **CERRADA CON SALVEDAD** (2026-08-12)

Ejecutado realmente (no `to-integrate/main.py` ni `example_report_demo.py`
importados literalmente — ambos tienen paths absolutos de otra maquina):
`aws_demo/tests/fixtures/generate_fixture.py`, una funcion reusable que
reimplementa el mismo flujo de `main.py` paso a paso: `read_bin_file` ->
`detrend_acoustic_bands` -> `extract_fvc_features` -> modelo
`best_model_FVC_only.pkl` -> `acc_perpendicular_projection` +
`get_fvc_segment_from_acc` -> `breath_phase_report` ->
`experimental_features` -> ensamblar `global_json_response`.

- **Bins**: 2, tomados de
  `model-fvc-sad/src/fvc_auto_segmenter_module/data/FVC_bin_testing/` (el
  unico lugar donde existe ese set de prueba), con sustitucion de los
  candidatos iniciales que no pasaron el quality check `is_optimal` de
  `get_fvc_segment_from_acc`. Los 2 finales viven copiados en
  `aws_demo/tests/fixtures/data/` — la fixture es autocontenida, no lee
  nada de `model-fvc-sad/` ni de `to-integrate/` en tiempo de ejecucion.
- **Demografia**: hardcodeada, 187cm/84kg (la misma que usa
  `to-integrate/main.py`), no los defaults 170/70 de `model-fvc-sad`.
- **Manejo del feature dataframe antes de predecir**: patron de
  `model-fvc-sad/lambda_handler.py` (drop de 1 columna + `reindex` contra
  `model.feature_names_in_`) — **no** el drop de 2 columnas sin reindex de
  `to-integrate/main.py`, que fue escrito para un modelo distinto
  (`rf_best_model_FVC_only.pkl`). Ver
  `specs/2026-08-11-fixture-referencia/requirements.md` para la evidencia.
- Detalle completo, todas las decisiones y desviaciones deliberadas: ver
  `specs/2026-08-11-fixture-referencia/` (`requirements.md`, `validation.md`).

**Salida real**: 2 archivos `global_json_response` congelados en
`aws_demo/tests/fixtures/` (con `_json_default` para tipos numpy), mas el
script generador y las graficas de revision visual. Es el punto de
comparacion para las fases siguientes.

**Salvedad explicita de cierre** (no es un cierre limpio):
- Fixture validada en Niveles 1 (sanity checks), 2 (determinismo) y 3
  (revision visual, firmada por `marlonbedoya-samay`, 2026-08-12) de
  `validation.md` — los 3 en verde.
- La rama de deteccion de ciclos periodicos de `experimental_features`
  (`ffrac_hi`/`plv`/`harB_correlation_std`) queda con su **paridad
  sobre respiracion normal PENDIENTE por datos**: los 2 bins actuales son
  maniobra FVC pura, sin seccion real de respiracion en reposo — ver
  `requirements.md`, "Bloqueo de datos". No bloquea el arranque de la Fase
  1, pero cualquier fase que dependa de validar esa rama especifica
  (potencialmente Fase 5/6) hereda este pendiente.

## Fase 1 — Scaffold canonico vacio — **CERRADA** (2026-08-12)

Creado `aws_demo/` con la estructura exacta de `lambda_step_template`:
`Dockerfile` (base `public.ecr.aws/lambda/python:3.10` + libs nativas
`libsndfile`/`gcc`/`gcc-c++` + `ENV MPLCONFIGDIR`/`NUMBA_CACHE_DIR`,
heredados de `model-fvc-sad/Dockerfile`; `CMD ["main.handler"]`), `main.py`
(handler stub que retorna `{"status": "ok", "message": "aws_demo scaffold
stub"}`, fijo, ignora `event`/`context`), `aux_functions.py` vacio,
`requirements.txt` vacio, `.dockerignore` (extendido con `.venv`/`specs`,
propios de `aws_demo`), `__init__.py`. Detalle completo en
`specs/2026-08-12-scaffold-canonico/` (`requirements.md`, `validation.md`).

**Desviacion registrada**: `requirements.txt` usa comentarios `#` en vez
del docstring literal de `lambda_step_template` — ese docstring rompe
`pip install -r requirements.txt` dentro del `Dockerfile`. Ver
`requirements.md` de esta fase.

**Salida real**: imagen Docker (`aws-demo-scaffold`) construye sin error;
handler stub responde identico a evento vacio y no vacio, sin excepciones
en los logs del contenedor (Runtime Interface Emulator). Sin logica de
negocio todavia — cierre limpio, sin salvedades (a diferencia de la Fase
0).

## Fases 2-9 (colapsadas) — Integracion directa — **CERRADA** (2026-08-12)

**Cambio de estrategia, registrado aqui explicitamente**: las Fases 2-9
originales (portar modulo por modulo sobre el scaffold canonico de la Fase
1, un paso pequeño a la vez) se **colapsaron en una sola entrega**, por
decision del usuario de priorizar velocidad ("entrega inmediata") sobre
portar de forma incremental. No es que las Fases 2-9 se hicieran una por
una y coincidan con su plan original — se ejecutaron de una vez, con un
enfoque distinto (ver abajo). Detalle completo, mapeo archivo por archivo y
hallazgos: ver la conversacion de esta fase (sin spec dedicado en
`specs/` — cambio ejecutado directamente sobre `aws_demo/` sin generar un
directorio `specs/YYYY-MM-DD-.../` propio, a diferencia de las Fases 0-1).

**Que se hizo, en vez del plan original**:
- **Base**: se copio `model-fvc-sad` completo (funcional, ya en formato
  AWS: `lambda_handler.py`, evento SNS, S3, DynamoDB, el modelo oficial) a
  la raiz de `aws_demo/`, reemplazando el scaffold vacio de la Fase 1.
  Alcance acotado a lo funcional (sin los `.bin` sueltos de prueba, sin
  `rf_best_model_FVC_only.pkl`, sin `README.md`/notebook de
  `model-fvc-sad`).
- **Injertado desde `to-integrate`** (lo que `model-fvc-sad` no tenia):
  `extract_fvc_features.py`, `breath_phase_app/`
  (`breath_phase_core.py`/`breath_phase_report.py`, con
  `experimental_features`), `fvc_auto_segmenter_module/src/acc_perpendicular_projection.py`.
- **Overlay, gana `to-integrate`** en modulos con el mismo nombre en ambos
  proyectos: `segmenter.py`, `detrend_acoustic_bands.py`, `DecodeBin.py`,
  `concavity_feature_extractor.py`, `derived_measures/` (identicos en
  ambos, no cambia nada en la practica), mas 2 casos no anticipados en el
  plan original pero resueltos con la misma regla:
  `PostEmdResidualActivity2.py` (la version de `to-integrate` corrige un
  bug de slicing de banda y agrega guards numericos) y
  `fvc_auto_segmenter_module/src/get_fvc_segment_from_acc.py` (1 linea de
  diff, normalizacion de `slope_signal` — la misma funcion que genero la
  fixture de la Fase 0).
- **Correccion critica no anticipada**: `load_decode_bin.py` (de
  `model-fvc-sad`) no normaliza el acelerometro (`acc / 16384`); el codigo
  injertado de `to-integrate` asume que ya viene normalizado. Se agrego
  esa normalizacion explicita en `lambda_handler.py`, justo despues del
  decode — sin esto, todo lo injertado habria fallado en silencio con
  valores de acc ~16384x mas grandes de lo esperado.
- **Enchufado aditivo en el handler**: `respiratory_movement`,
  `exhalation_segment_seconds`, `breath_phase_report` y
  `experimental_features` se agregan al `response` que ya escribe
  `lambda_handler.py` en DynamoDB, sin tocar `fvc_prediction`,
  `fvc_probabilities`, `fvc_classes` ni `status`. Envueltos en su propio
  `try/except` no bloqueante (mismo patron que la generacion de imagen ya
  existente) — si fallan, la prediccion FVC que ya funcionaba se guarda
  igual, esos 4 campos nuevos quedan en `None`.
- **`requirements.txt`**: se agrego `mahotas` (usado por
  `experimental_features`), unica dependencia nueva.
- **Archivos huerfanos de la Fase 1** (`main.py`, `aux_functions.py`,
  `__init__.py`, con `CMD main.handler`) — **eliminados**. El `Dockerfile`
  ahora usa `CMD ["lambda_handler.handler"]` (convencion de
  `model-fvc-sad`), no la canonica de `lambda_step_template`.
- **Validado localmente** (sin mocks de AWS, sin invocar
  `handler(event, context)` completo): un script
  (`aws_demo/tests/local_integration_check.py`) importa `lambda_handler.py`
  y llama directo a sus mismas funciones sobre un `.bin` de la Fase 0.
  Resultado identico a la fixture congelada
  (`fvc_prediction=0`, mismas `probabilities`, mismo `n_valid_cycles=5/8`
  para `rl_meas_dsp_20260317_154559_3f87.bin`) — paridad confirmada contra
  el "punto cero".

**Lo que NO se hizo (deferido, ver Fases 12-13 abajo)**: contenerizar y
correr dentro de Docker con un evento SNS simulado + mocks de
S3/DynamoDB/SNS (eso seria mas fiel a produccion, pero se salto por
"entrega inmediata"); tampoco se sembro un usuario de prueba con 187/84 en
DynamoDB (la decision de demografia de la Fase 9 original sigue vigente
como diseño de la fixture, pero se basaba en una tabla/atributo
incorrectos — ver Fase 12 nueva abajo); tampoco se recupero el formato
canonico de `lambda_step_template` (Fase 1) — `aws_demo` hoy usa la
convencion de `model-fvc-sad` (`lambda_handler.py`/`lambda_handler.handler`),
no `main.py`/`main.handler`. Ver `mission.md` para la nota explicita sobre
este deferral.

### Actualizacion posterior al cierre (2026-08-12) — corte de 25s en la rama de ciclos

Ya cerrada esta fase, se aplico un cambio adicional (a peticion explicita
del usuario, "pegalo tal cual") sobre `breath_phase_report`/
`experimental_features` en `lambda_handler.py` y
`aws_demo/tests/local_integration_check.py`: el corte a los primeros 25s
de la grabacion que ya existe en `to-integrate/main.py` (L65-66), asumiendo
que esa ventana es respiracion normal previa a la maniobra FVC.

- **Primer intento** (pegado literal de `to-integrate/main.py`): crasheaba
  para los 2 bins de la Fase 0 —
  `boolean index did not match indexed array along axis 0; size of axis is
  250 but size of corresponding boolean axis is 249`. Causa: `acc` trae 1
  muestra mas que `internal_mic` por el hardware (por eso, sin truncar,
  `acc[1:]` se empareja con `internal_mic` completo); al aplicar el mismo
  limite superior a `acc[1:N]` y a `internal_mic[:N]` por separado, quedan
  desfasados en 1 muestra.
- **Fix aplicado**: alinear `acc[1:]` con `internal_mic` primero
  (`acc_aligned`), y **luego** aplicar el corte de 25s a ambos por igual
  (`acc_aligned[:n_25s]`, `internal_mic[:n_25s]`) — asi quedan del mismo
  tamaño con cualquier valor de corte. Ya no crashea.
- **Cambio de comportamiento respecto a la fixture de la Fase 0** (que usa
  la señal completa, sin este corte) — verificado con los mismos 2 bins:
  - `rl_meas_dsp_20260317_154559_3f87.bin`: `n_valid_cycles` baja de 5
    (fixture, señal completa) a **2** (con el corte de 25s) — pasa a caer
    en el path de `error`.
  - `rl_meas_dsp_20260317_164248_3f87.bin`: `n_valid_cycles` sube de 0
    (fixture) a **4** (con el corte de 25s) — ahora calcula
    `ffrac_hi`/`plv`/`harB_correlation_std` con valor real, donde antes
    caia en `error`.
  - **Consecuencia explicita**: con estos 2 bins (maniobra FVC pura, sin
    seccion real de respiracion en reposo, ver "Bloqueo de datos" en
    `specs/2026-08-11-fixture-referencia/requirements.md`), el corte de
    25s invierte cual de los 2 bins tiene metricas reales. El handler ya
    **no** reproduce byte-a-byte la seccion `experimental_features` de la
    fixture congelada de la Fase 0 para estos bins — es un cambio
    deliberado y conocido, no un bug de portado. La fixture de la Fase 0
    sigue siendo valida como "punto cero" de `to-integrate` sin este
    corte; la paridad de esta rama especifica contra el handler con el
    corte de 25s queda pendiente de verificar con bins que si tengan una
    seccion real de respiracion en reposo (Fase 11 abajo).
- Sin commitear todavia.

## Fase 10 — Guardar el JSON de resultado en S3 — **IMPLEMENTADA** (2026-08-12)

`lambda_handler.py` subia a S3 unicamente la imagen PNG de resultado
(`s3://{raw_bucket}/public/inference/{sample_name}.png`); el JSON completo
(`fvc_result`, con `breath_phase_report`/`experimental_features` ya
enchufados) solo se escribia en DynamoDB. Se agrego una funcion dedicada,
`upload_result_json(s3_client, bucket, sample_name, fvc_result)`, que sube
ese mismo `fvc_result` como `.json` al mismo bucket y prefijo que la
imagen: `s3://{raw_bucket}/public/inference/{sample_name}.json`.

- Aditivo, no bloqueante — nuevo bloque `try/except` en `handler()` (mismo
  patron que la generacion de imagen y el bloque de
  `breath_phase_report`/`experimental_features`: si falla, solo hace
  `warning`, no tumba la prediccion FVC ni el resto del flujo).
- La construccion del dict `fvc_result` se movio antes del bloque de
  imagen (antes vivia solo dentro del bloque de DynamoDB) para que tanto
  la subida a S3 como la escritura en DynamoDB usen el mismo dict ya
  armado — no se duplica su construccion.
- Usa `_json_default` (ya existia en `lambda_handler.py`) para serializar
  los tipos numpy — mismo helper, sin duplicar logica.
- No cambia lo que se escribe en DynamoDB — es una salida adicional, no un
  reemplazo.

**Validado sin AWS real**: se probo `upload_result_json` con un
`s3_client` falso (clase que solo registra la llamada, sin red) sobre un
JSON real de la Fase 0 — confirma `Bucket`/`Key`
(`public/inference/muestra123.json`)/`ContentType='application/json'`
correctos, `Body` en bytes, y que el JSON hace round-trip completo
(mismas claves). No se probo contra un bucket S3 real (eso requeriria
credenciales/mocks de AWS, fuera del alcance de esta fase).

**Salida real**: por cada ejecucion exitosa, el JSON completo del
resultado queda tambien disponible en S3, junto a la imagen, sin tocar
DynamoDB ni los campos existentes. Sin commitear todavia.

## Fase 11 — Pruebas locales con bins reales nuevos — **EJECUTADA** (2026-08-12)

Se corrio `aws_demo/tests/local_integration_check.py` sobre 3 `.bin`
nuevos del usuario, copiados a `aws_demo/tests/local_bins/`
(`rl_meas_dsp_20260812_114010_dc84.bin`, `..._114226_dc84.bin`,
`..._114418_dc84.bin`) — primera corrida del pipeline integrado sobre
datos distintos a los 2 de la Fase 0.

- **2 de 3 exitosos**, y **resuelven parcialmente el "Bloqueo de datos"**
  pendiente desde la Fase 0: `..._114226_dc84.bin` y `..._114418_dc84.bin`
  tienen su `exhalation_segment_seconds` en `[32.5s, 39.1s]` y
  `[30.8s, 39.3s]` — la maniobra FVC pasa **despues** del corte de 25s, asi
  que esa ventana si captura respiracion en reposo real. Resultado:
  `n_valid_cycles=5/5` en ambos (100% de los ciclos periodicos detectados
  son validos), `ffrac_hi`/`plv`/`harB_correlation_std` con valor real,
  tasa respiratoria ~15-16 bpm (fisiologicamente plausible). Detalle
  completo en `specs/2026-08-11-fixture-referencia/requirements.md`,
  "Bloqueo de datos" — seccion "Resuelto parcialmente".
- **1 de 3 fallo**: `rl_meas_dsp_20260812_114010_dc84.bin` — segmento
  `FastExhale` detectado de solo 0.20s (mala calidad de señal,
  `get_fvc_segment_from_acc` casi no encontro nada que segmentar),
  `extract_fvc_features` fallo internamente y devolvio `[]`. Es el mismo
  comportamiento de error que ya existia en
  `to-integrate/src/extract_fvc_features.py` (no nuevo); en el handler
  real esto da el codigo de error `5011`, controlado, no un crash.

**No se regenero ni extendio la fixture congelada de la Fase 0** — esto es
evidencia corrida por fuera, con datos nuevos, no una fixture formal.

**Salida real**: 2 JSON en `aws_demo/tests/local_integration_output/`
(`..._114226_dc84.json`, `..._114418_dc84.json`); el tercer `.bin` no
produce JSON (fallo antes de esa etapa). Resultado registrado en
`requirements.md` de la Fase 0.

## Fase 12 — Corregir la fuente real de demografia en DynamoDB — **IMPLEMENTADA, PERO INCOMPLETA** (2026-08-12)

**Actualizacion (2026-08-12, mismo dia)**: el usuario confirmo que el
supuesto clave de esta fase — buscar el item por `Key={'id':
execution_id}` — **tambien es incorrecto**. `execution_id` no es un valor
que exista en esta tabla. Ver Fase 13 (nueva) abajo para la correccion
real, todavia sin implementar — se decidio documentarla primero y
resolverla despues de depurar el fallo del `.bin`
`rl_meas_dsp_20260812_114010_dc84.bin` (ver mas abajo en la
conversacion/commits de esta fase). Lo que si sigue vigente de esta
entrada: la tabla es `EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod`,
partition key `id`, y el atributo es `commets` (SIC, con typo) conteniendo
un JSON con `demo_height_cm`/`demo_weight_kg`. Lo que cambia es *que valor*
se usa para buscar el item y *cual* item de los que haya (ver Fase 13:
hay que filtrar por `eventType=4`).

`get_patient_demographics(user_id)` se habia heredado tal cual de
`model-fvc-sad/lambda_handler.py` (Fases 2-9 colapsadas) sin verificar
contra la fuente real de datos. Esa version asumia una tabla `Users-*`
generica, buscada por `ExclusiveStartTableName`, con atributos `height`/
`weight` directos sobre el item, buscado por `Key={'id': user_id}`. **El
usuario confirmo (2026-08-12) que era incorrecto** — la fuente real:

- **Tabla**: `EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod` (no
  `Users-*`), con partition key **`id` (String)** — confirmado en la
  consola de AWS por el usuario.
- **Valor de `id`**: **`execution_id`** (confirmado por el usuario) — el
  mismo valor que ya se usa para `process_table.update_item(Key={'id':
  execution_id}, ...)`, no `user_id`.
- **Atributo**: **`commets`** (no `height`/`weight` directos) — **SIC,
  asi esta escrito de verdad en la base de datos, con typo**. El usuario
  lo aclaro explicitamente el 2026-08-12 despues del primer intento de
  esta fase, que uso `comments` (bien escrito) por asumir la ortografia
  correcta — con ese nombre, `item['comments']` habria lanzado
  `KeyError` en cada ejecucion real y caido en el fallback **en
  silencio**, sin que nadie lo notara (el mismo `except Exception`
  generico que cubre "no existe"/"JSON invalido" tambien habria cubierto
  este error, indistinguible en los logs de un item legitimamente sin
  demografia). Un string JSON, ej.
  `{"demo_height_cm":80,"demo_weight_kg":80}` — se parsea con
  `json.loads`. Las claves internas del JSON (`demo_height_cm`/
  `demo_weight_kg`) si coinciden exactamente con las que usa
  `patient_demo` en el resto del pipeline, sin remapear nombres — el typo
  es solo en el nombre del atributo de DynamoDB, no en el contenido.

**Implementado en `lambda_handler.py`**:
- Nombre del atributo en una constante dedicada,
  `EVENT_MEASUREMENT_COMMENTS_ATTR = "commets"`, con comentario `# SIC`
  explicito — para que quede visible y no se "corrija" por accidente en
  una limpieza futura sin volver a leer este roadmap.
- `get_patient_demographics(execution_id)` (antes `user_id`) — consulta
  `dynamodb.Table(EVENT_MEASUREMENT_TABLE)`, `get_item(Key={'id':
  execution_id})`, `json.loads(item[EVENT_MEASUREMENT_COMMENTS_ATTR])`,
  extrae `demo_height_cm`/`demo_weight_kg`. Fallback a 170cm/70kg (mismo
  default de produccion que ya existia) si el item no existe, el atributo
  falta, no es JSON valido, o no trae esas 2 claves — un solo `except
  Exception` cubre los 4 casos, igual que la version anterior.
- Sitio de la llamada en `handler()` actualizado: `get_patient_demographics(execution_id)`
  en vez de `get_patient_demographics(user_id)` (`user_id`/`userId` del
  evento se sigue logueando, pero ya no se usa para la demografia).

**Validado sin AWS real** (mismo patron que `upload_result_json` en la
Fase 10): con un `dynamodb.Table` falso, 4 casos — `commets` valido
(`(80.0, 80.0)`, coincide con el ejemplo dado), item inexistente,
`commets` no es JSON valido, y `commets` JSON valido pero sin las claves
esperadas — los 3 ultimos caen correctamente en el fallback
`(170.0, 70.0)`. Se agrego ademas una prueba negativa explicita: un item
con el atributo bien escrito (`comments`, sin el typo) **tambien** cae en
el fallback — confirma que el codigo busca `commets` de verdad, no que el
nombre de la constante cambio sin efecto real.

**Sin resolver, fuera del alcance de esta fase**: si la version vieja
(`Users-*`/`height`/`weight`) tenia algun uso real en otro lado — no se
verifico (no hay forma de saberlo desde este repo); solo se corrigio la
copia de `aws_demo/lambda_handler.py`, `model-fvc-sad/` no se toco.

**Impacto en fases ya planeadas**: la Fase 9 original (ver "Fases 2-9
colapsadas" arriba) y la Fase 15 (limpieza a formato canonico, abajo)
mencionaban "sembrar un usuario de prueba 187/84 en DynamoDB" para validar
paridad — esa siembra apuntaba a la tabla/atributo incorrectos, y ahora
tambien al valor de busqueda incorrecto (ver Fase 13 abajo). Se actualiza
de nuevo una vez la Fase 13 quede resuelta.

## Fase 13 — Corregir el valor y filtro de busqueda de demografia — **IMPLEMENTADA** (2026-08-12)

**Continuacion de la Fase 12** — el usuario confirmo (2026-08-12) que
`execution_id` tampoco es el valor correcto para buscar en
`EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod`. Las columnas reales de
esa tabla (confirmadas por el usuario, viendola directamente):

```
id, __typename, _lastChangedAt, _version, active, commets, createdAt,
dateSamay, eventType, label, measurementId, pathFile, timestamp,
updatedAt, userId
```

**Regla de negocio confirmada**: hay que elegir el item cuyo `eventType`
sea **`4`** (numero, no string), y leer su atributo `commets` — para un
mismo paciente/medicion puede haber varios items (varios `eventType`), y
solo el de `eventType=4` trae la demografia.

**Flujo de busqueda confirmado por el usuario (2026-08-12) — 2 tablas, 2 pasos**:

1. **`Measurements-z24biqyk4zffnademfzpwiy3ui-prod`**: buscar el item cuya
   columna **`measurementBinUrl`** sea `measurements/{sample_name}` (el
   `sample_name` ya disponible en el evento SNS) — **con la extension
   `.bin`**; si `sample_name` no la trae ya, hay que agregarla antes de
   comparar. De ese item, tomar su **`id`** (string) — ese valor pasa a
   ser el `measurementId` del paso 2.
2. **`EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod`**: buscar por la
   columna **`measurementId`** = el `id` obtenido en el paso 1 — puede
   haber varios items para ese `measurementId` (varios `eventType`); de
   esos, tomar el que tenga **`eventType=4`** y leer su `commets`.

Ninguno de los 2 pasos es un `get_item` por partition key directo:
- Paso 1 filtra por `measurementBinUrl`, que **no** es la partition key de
  `Measurements-...` (la partition key de esa tabla es presumiblemente
  `id`, igual que en `EventMeasurement-...`, pero no se ha confirmado en
  consola) — requiere `scan`+filtro o un GSI sobre `measurementBinUrl`.
- Paso 2 filtra por `measurementId`, que tampoco es la partition key de
  `EventMeasurement-...` (esa es `id`, ya confirmado) — requiere
  `scan`+filtro o un GSI sobre `measurementId`.

**GSI confirmados por el usuario en la consola de AWS (2026-08-12)**:
- `Measurements-z24biqyk4zffnademfzpwiy3ui-prod` **si tiene GSI**:
  `byMeasurementBinUrl`, `byMeasurementInParquet`, `byTestSampleId`,
  `byUserId`. Paso 1 usa **`query`** sobre `byMeasurementBinUrl`
  (eficiente, no escanea toda la tabla).
- `EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod` **no tiene ningun
  GSI** (el selector de "tabla o indice" en la consola solo lista la
  tabla, sin seccion "Indice"). Paso 2 usa **`scan`+`FilterExpression`**
  por `measurementId` y `eventType=4` — mas lento (recorre toda la
  tabla; se observaron >=300 items en una pagina al explorarla sin
  filtro), pero es lo unico disponible sin crear un GSI nuevo (fuera de
  alcance de esta fase — no se modifica infraestructura de AWS desde
  aqui).

**Decisiones aun pendientes (no asumir, preguntar si hace falta)**:
- Como se compara `measurementBinUrl` contra `measurements/{sample_name}`
  — coincidencia exacta de string, o el campo trae mas contexto (querystring,
  bucket, etc.) que requiera `contains`/`begins_with` en vez de igualdad.
  Se probara con igualdad exacta primero (mas simple), ajustando si el
  `query` no encuentra nada con datos reales conocidos.
- Que hacer si el paso 1 no encuentra ningun item, o el paso 2 no
  encuentra ningun `eventType=4` para ese `measurementId` — se usa el
  mismo fallback 170/70 ya existente, no un codigo de error distinto
  (consistente con como ya se manejan los demas casos de "no hay dato").
- Que hacer si el paso 2 encuentra **mas de un** item con `eventType=4`
  para el mismo `measurementId` — no deberia pasar segun la regla de
  negocio, pero si pasa, se toma el primero que devuelva el `scan` (no
  hay logica de "mas reciente" por ahora); se revisita si aparece en la
  practica.

**Depuracion del `.bin` (2026-08-12) — RESUELTA, ya no bloquea esta fase**:
antes de implementar esta correccion, se priorizo depurar por que
`rl_meas_dsp_20260812_114010_dc84.bin` falla en el pipeline integrado
(`extract_fvc_features` -> `ValueError: The signal has fewer elements
than k`, ver conversacion/commits de la Fase 11), porque el usuario
inicialmente reporto que corria correctamente en su algoritmo local de
referencia. El usuario confirmo que esa comparacion se habia hecho contra
una version desactualizada/erronea de su script local — al validar de
nuevo, el fallo es **consistente** entre su algoritmo y el pipeline
integrado. Se confirma la conclusion original de la Fase 11: es un
problema real de la grabacion (segmento de exhalacion casi inexistente,
0.2s), no un bug de la integracion. No se requiere ningun cambio de
codigo por esto.

**Implementado en `lambda_handler.py`**:
- `get_patient_demographics(sample_name)` (antes `execution_id`, que
  tampoco era correcto) — paso 1: `dynamodb.Table(MEASUREMENTS_TABLE).query(IndexName=MEASUREMENTS_BIN_URL_INDEX,
  KeyConditionExpression=Key("measurementBinUrl").eq(f"measurements/{sample_name}.bin"))`
  (agrega `.bin` solo si `sample_name` no la trae ya); toma `Items[0]['id']`.
  Paso 2: `dynamodb.Table(EVENT_MEASUREMENT_TABLE).scan(FilterExpression=Attr("measurementId").eq(measurement_id) & Attr("eventType").eq(4))`;
  toma `Items[0]`, parsea `commets` con `json.loads`.
- Constantes nuevas: `MEASUREMENTS_TABLE`, `MEASUREMENTS_BIN_URL_INDEX`
  (el GSI), `EVENT_TYPE_DEMOGRAPHICS = 4`.
- Sitio de la llamada en `handler()` actualizado:
  `get_patient_demographics(sample_name)` (`sample_name` ya estaba
  disponible desde el inicio del handler, no requirio extraer nada
  nuevo del evento).
- Import nuevo: `from boto3.dynamodb.conditions import Attr, Key`.

**Validado sin AWS real**: con tablas `Measurements`/`EventMeasurement`
falsas (objetos Python que emulan `query`/`scan` sobre expresiones reales
de `boto3.dynamodb.conditions`), 4 casos — flujo completo exitoso
(`(80.0, 80.0)`), `sample_name` que ya trae `.bin` (mismo resultado, no se
duplica la extension), `measurementBinUrl` sin coincidencia (fallback
170/70), y `measurementId` encontrado pero sin ningun `eventType=4`
(fallback 170/70). Sin regresion en `local_integration_check.py` sobre
los 2 bins de la Fase 0.

**Salida real**: `get_patient_demographics` resuelve el `measurementId`
real via `Measurements-...-prod`/`measurementBinUrl` (paso 1, `query` con
GSI), busca en `EventMeasurement-...-prod` por ese `measurementId`
filtrando `eventType=4` (paso 2, `scan`+filtro, sin GSI disponible), lee
`commets`, con el mismo fallback a 170/70 si cualquiera de los 2 pasos no
encuentra nada. Sin comitear todavia.

## Fase 14 — Fix de despliegue: base image generica rompia el arranque de Lambda — **IMPLEMENTADA** (2026-08-13)

El usuario modifico el `Dockerfile` fuera de este repo (no comiteado) para
resolver un problema de compilacion contra la imagen oficial de AWS
(`public.ecr.aws/lambda/python:3.10`) — cambio la base a
**`python:3.11-slim`** (Debian generico, no una imagen de AWS Lambda) para
poder instalar los paquetes nativos con `apt-get`. Al desplegar esa imagen
a Lambda, la ejecucion fallaba de inmediato:

```
INIT_REPORT Init Duration: 0.25 ms  Phase: init  Status: error  Error Type: Runtime.InvalidEntrypoint
```

**Causa raiz**: `python:3.11-slim` no es una imagen base de AWS Lambda —
no trae el *Runtime Interface Client* (el programa que implementa el
Runtime API de Lambda y sabe interpretar `CMD ["lambda_handler.handler"]`
como "importa el modulo, llama la funcion") ni el `ENTRYPOINT` que lo
arranca. Sin eso, Lambda no tiene como invocar el handler — de ahi el
error, con duracion de init casi cero porque falla *antes* de que el
codigo corra (no es un crash en tiempo de ejecucion, es un rechazo de la
capa de orquestacion de Lambda).

**Descartadas como causa** (verificado, no solo supuesto):
- **Arquitectura de CPU** (`arm64` vs `x86_64`) — la imagen construida
  localmente (Mac Apple Silicon, sin `--platform`) sale `arm64`
  (`docker inspect --format '{{.Architecture}}'`), y la funcion Lambda ya
  esta configurada como `arm64` en la consola — coinciden, no hay
  mismatch.
- **Que el handler viva en `lambda_handler.py` y no en `main.py`** — Lambda
  invoca lo que se le indique en `CMD` (aqui, `lambda_handler.handler`),
  no requiere un nombre de archivo especifico. Es una diferencia de
  convencion frente al formato canonico de `lambda_step_template`
  (ver Fase 15 abajo), no una causa de este error.

**Fix aplicado a `aws_demo/Dockerfile`** (mantiene la base Debian del
usuario, que si resuelve el problema de compilacion original — no se
revierte a la imagen de AWS):
- `RUN pip3 install --no-cache-dir awslambdaric` — el *Runtime Interface
  Client* que cualquier imagen no-AWS necesita instalar manualmente
  (patron documentado por AWS para "imagenes base personalizadas").
- `ENTRYPOINT [ "python3", "-m", "awslambdaric" ]` — arranca el RIC,
  que si sabe interpretar el `CMD` como antes.

**2 problemas adicionales encontrados y corregidos en el mismo fix** (se
habrian manifestado justo despues de arreglar el entrypoint, no eran
visibles hasta este punto):
- **`boto3` faltaba en `requirements.txt`** — las imagenes oficiales de
  AWS Lambda lo traen preinstalado (por eso nunca hizo falta declararlo
  explicitamente, ver `tech-stack.md`); `python:3.11-slim` no. Sin esto,
  `import boto3` en la primera linea de `lambda_handler.py` habria
  fallado con `Runtime.ImportModuleError` en cuanto se resolviera el
  entrypoint. Agregado: `boto3>=1.28`.
- **`scikit-learn` sin version fijada** (`>=1.3`) resolvio a `1.9.0` en la
  imagen nueva, mientras que `best_model_FVC_only.pkl` se entreno/pickleo
  con `1.7.2` (la version que si esta pineada implicitamente al usar
  `aws_demo/.venv` para todo el trabajo local de las Fases 0-13) —
  generaba `InconsistentVersionWarning` al cargar el modelo, riesgo real
  de resultados distintos a la fixture. Fijado: `scikit-learn==1.7.2`.

**Validado end-to-end dentro del contenedor real** (mismo Dockerfile que
se va a desplegar, no solo el venv local):
- `docker build` termina sin error, imagen `arm64`, `Entrypoint`/`Cmd`
  correctos (verificado con `docker inspect`).
- `import lambda_handler` funciona (con `AWS_DEFAULT_REGION` seteado,
  igual que lo inyecta Lambda en produccion) — sin warnings de version
  tras fijar `scikit-learn==1.7.2`.
- Pipeline completo corrido **dentro del contenedor** sobre
  `rl_meas_dsp_20260317_154559_3f87.bin` (Fase 0): `prediction=0`,
  `probabilities=[0.6758240032110626, 0.3241759967889376]` — **identico**
  a la fixture congelada.

**Salida real**: `aws_demo/Dockerfile` y `aws_demo/requirements.txt`
corregidos; falta que el usuario reconstruya, empuje a ECR y vuelva a
desplegar la funcion Lambda para confirmar en AWS real (no solo local).

## Fase 15 — Limpieza a formato canonico (pendiente, no bloqueante)

Migrar `aws_demo` de la convencion de `model-fvc-sad`
(`lambda_handler.py`/`lambda_handler.handler`) de vuelta al formato
canonico de `lambda_step_template` (`main.py` con `handler(event, context)`,
`aux_functions.py`, `__init__.py`, `CMD main.handler`) sin perder ninguna
de las capacidades injertadas en las Fases 2-9 colapsadas, el guardado de
JSON en S3 de la Fase 10, la correccion de demografia de las Fases 12-13,
ni el fix de despliegue de la Fase 14 (base `python:3.11-slim` +
`awslambdaric`, no la imagen de AWS — revisar si se mantiene esa base o
se vuelve a intentar la de AWS ahora que se sabe cual era el problema de
compilacion original). Incluye: contenerizar y validar con un evento SNS
simulado + mocks de S3/DynamoDB de las 2 tablas de demografia (lo que la
Fase 9 original queria y no se hizo por la entrega inmediata), sembrando:
- Un item de prueba en `Measurements-z24biqyk4zffnademfzpwiy3ui-prod` con
  `measurementBinUrl='measurements/<sample_name del evento simulado>.bin'`
  y un `id` de prueba.
- Un item de prueba en `EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod`
  con `measurementId=<ese mismo id>`, `eventType=4` (numero) y
  `commets='{"demo_height_cm":187,"demo_weight_kg":84}'` (SIC, `commets`
  con typo) — 187/84, la demografia de la fixture de la Fase 0.

Tablas, atributos y regla de `eventType=4` ya confirmados por las Fases
12-13; el flujo exacto de 2 pasos (`measurementBinUrl` -> `id` ->
`measurementId` -> `eventType=4`) depende de como quede implementada la
Fase 13.

**Salida**: `aws_demo` en formato canonico, con paridad de funcionalidad
verificada end-to-end dentro de un contenedor — cierre formal del criterio
de exito del README.

## Fase 16 — Documentar como plantilla (idea de futuro, no bloqueante)

`README.md` de `aws_demo` explicando como se porto desde `to-integrate` a
formato AWS, para que sirva de plantilla al portar otros pipelines.

## Fase 17 — Reglas de calidad del autosegmentador — **CERRADA CON SALVEDAD** (2026-08-26)

3 cambios aditivos sobre `get_fvc_segment_from_acc` (autosegmentacion de
la maniobra FVC), implementados en 5 grupos con commit propio cada uno
sobre `aws_demo/fase17-calidad-segmentador`, ninguno toca
`fvc_prediction`/`fvc_probabilities`/`fvc_classes` en el camino feliz.
Detalle completo, decisiones y evidencia real de los 7 bins probados:
`specs/2026-08-26-calidad-segmentador/` (`plan.md`, `requirements.md`,
`validation.md`).

- **Bloque `quality` en el JSON de salida** (`fvc_result`, 8a key):
  captura el gate de calidad de acelerometro (`review_measurement_quality`,
  MANGO + entropia espectral) que ya se calculaba dentro de
  `get_fvc_segment_from_acc` y se descartaba con `_, _`. Formato
  `{"score", "assessment": low/medium/high, "details": leyenda,
  "is_optimal"}`, umbrales `QUALITY_SCORE_LOW_MAX=0.40`/
  `QUALITY_SCORE_HIGH_MIN=0.70`. `None` si el bloque de reporte falla,
  mismo patron que `respiratory_movement`/`breath_phase_report`.
- **Gate de duracion minima (6s, sin techo)**: `get_fvc_segment_from_acc`
  lanza `FVCSegmentTooShortError` si `(peak2-peak1)/fs < 6.0`.
  `extract_fvc_features.py` la re-lanza puntualmente (antes tragaba todo
  con `except Exception: return []`) para que `lambda_handler.py` la
  capture distinguible con **codigo `5012`** (nuevo, junto a
  `5002`/`5010`/`5011`), antes de su `except Exception` generico que
  sigue dando `5011` para cualquier otro error.
- **Ventana de busqueda del autosegmentador unificada a 30s**: nuevo
  parametro `search_start_sec=30.0` — el autosegmentador ignora
  candidatos a pico antes de esa marca; el corte de "respiracion normal"
  de `breath_phase_report`/`experimental_features` (antes 25s,
  hardcodeado en 2 sitios) se unifico al mismo valor.
  `review_measurement_quality` y `z_pure` siguen operando sobre el `acc`
  completo, sin ventanear.

**Salvedad explicita de cierre** (no es un cierre limpio, igual que la
Fase 0): la ventana de 30s **invalida los 2 bins de la fixture congelada
de la Fase 0** como referencia del autosegmentador —
`rl_meas_dsp_20260317_154559_3f87.bin` (maniobra real en `[10.7s,
19.4s]`) y `..._164248_3f87.bin` (`[12.0s, 25.2s]`), ambas antes de 30s,
ya no se detectan: caen en un segmento degenerado de 0.1s post-ventana
que dispara el gate de 6s (`code: '5012'`). Decision explicita del
usuario, tomada con la evidencia completa antes de implementar — la
fixture de la Fase 0 sigue siendo valida como "punto cero" de
`to-integrate` sin este cambio, pero no como regresion esperada de la
Fase 17 en adelante. Los bins de la Fase 11 con maniobra real despues de
30s (`114226_dc84.bin`, `114418_dc84.bin`) mantienen paridad exacta.

**Hallazgo fuera de alcance, sin arreglar**: probando el `.bin` nuevo
(`rl_meas_dsp_20260814_085435_dc84.bin`, agregado despues de la Fase 11)
aparecio un bug preexistente — `concavity_feature_extractor.py` no
maneja `consensus_segment=None` (ninguna banda del acelerometro con
candidato MANGO valido), lo que hoy hace crashear `lambda_handler.py`
**sin ningun codigo `50xx` controlado** (`Runtime.UnhandledException`
crudo). No lo toca ninguno de los 4 grupos de esta fase — queda
registrado para una fase futura dedicada al manejo de errores de
`extract_fvc_features`. Ver `validation.md`, "Hallazgo fuera de
alcance".

**Salida real**: `aws_demo/lambda_handler.py`,
`aws_demo/src/fvc_auto_segmenter_module/src/get_fvc_segment_from_acc.py`,
`aws_demo/src/extract_fvc_features.py` y
`aws_demo/tests/local_integration_check.py` modificados; 7 bins
corridos con evidencia real documentada en `validation.md` (Niveles
1-5, todos en verde salvo el hallazgo fuera de alcance).

## Fase 18 — Error controlado cuando MANGO no encuentra bandas validas — **CERRADA** (2026-08-26)

Fase corta y dedicada, resuelve el "Hallazgo fuera de alcance" que quedo
documentado al cerrar la Fase 17: `rl_meas_dsp_20260814_085435_dc84.bin`
hacia crashear `lambda_handler.py` con `Runtime.UnhandledException` crudo
(`TypeError: 'list' object is not a mapping`), sin ningun codigo `50xx`
escrito en `ProcessExecution`. Implementada en 3 grupos con commit propio
cada uno sobre `aws_demo/fase18-error-mango-sin-bandas` (creada desde
`aws_demo/integracion-directa` **con la Fase 17 ya mergeada**, para tener
disponibles el bin de reproduccion y el patron
`FVCSegmentTooShortError`/`5012` a replicar). Detalle completo:
`specs/2026-08-26-error-mango-sin-bandas/` (`plan.md`, `requirements.md`,
`validation.md`).

**Causa raiz**: `multi_band_voting()` devuelve `consensus_segment=None`
cuando ninguna de las 3 bandas del acelerometro tiene un candidato de
decaimiento exponencial MANGO valido (caso ya contemplado en
`concavity_feature_extractor.py:274-276`); `extract_concavity_features_cross_band()`
no chequeaba ese caso y desempacaba `None` sin guardia
(`concavity_feature_extractor.py:501`). Esto ocurria dentro de
`review_measurement_quality.py`, que no tenia ningun `try/except` — la
excepcion subia cruda hasta que `extract_fvc_features.py` la tragaba con
su `except Exception` generico (devolvia `[]` en vez de re-lanzar), y
`lambda_handler.py` terminaba crasheando al desempacar `**features` sobre
una lista vacia, **fuera de cualquier bloque `try/except`**.

**Fix, siguiendo exactamente el patron de `FVCSegmentTooShortError`/`5012`
de la Fase 17**:
- Excepcion nueva `MangoConsensusNotFoundError`, definida en
  `review_measurement_quality.py` (donde se lanza) — no en
  `concavity_feature_extractor.py`, que sigue sin tocar.
- Guard justo despues de `multi_band_voting()`, antes de usar
  `consensus_segment`.
- `extract_fvc_features.py` la re-lanza con un `except` especifico antes
  del generico (que sigue tragando cualquier otro error, sin cambios).
- `lambda_handler.py` la captura con un `except` especifico antes del
  generico (`5011`), escribe **codigo `5013`** (nuevo, siguiente libre
  despues de `5012`) con el mensaje real en `ProcessExecution`.
- **Decision de producto**: la medicion aborta (sin fallback) cuando esto
  pasa — igual que `5011`/`5012`. Se evaluo y se descarto un fallback (la
  segmentacion podria seguir sin calidad MANGO, ya que
  `min_entropy_axis` se calcula antes e independiente de MANGO) por
  alcance — queda como pendiente para una fase futura si aparece en
  produccion con frecuencia.
- El otro sitio que usa el mismo patron (`extract_fvc_features.py`, MANGO
  sobre el segmento acustico) **no se toco** — ya degradaba con gracia
  por su propio `try/except` local, nunca crasheaba.

**Verificado, cero regresion**: `rl_meas_dsp_20260814_085435_dc84.bin`
ahora da `code: '5013'` con mensaje claro en vez de crashear;
`rl_meas_dsp_20260812_114226_dc84.bin`/`..._114418_dc84.bin` (bins con
MANGO valido) dieron JSON **byte-identico** al ya comiteado en la Fase
17 — el guard nuevo no toca el camino feliz; `..._114010_dc84.bin` (Fase
17) sigue en `5012`, sin mezclarse con el codigo nuevo.

**Salida real**: `aws_demo/src/fvc_auto_segmenter_module/src/review_measurement_quality.py`,
`aws_demo/src/extract_fvc_features.py` y `aws_demo/lambda_handler.py`
modificados; evidencia real en `validation.md`. Cierre limpio, sin
salvedades.
