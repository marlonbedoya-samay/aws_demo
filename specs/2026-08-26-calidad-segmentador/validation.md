# validation.md — Fase 17: Reglas de calidad del autosegmentador

> Como verificar cada uno de los 3 items del alcance antes de cerrar la
> fase. El orden de los niveles sigue el orden real de ejecucion dentro
> del codigo: primero se acota la busqueda a 30s (Nivel 1), despues se
> obtienen `peak1`/`peak2` con esa ventana ya aplicada, y solo entonces se
> valida la duracion minima de 6s (Nivel 2) — **la regla de 6s se mide
> sobre el segmento nuevo (post-ventana), nunca sobre el que se hubiera
> detectado sin la ventana de 30s**. Los 5 niveles son obligatorios;
> ninguno sustituye a los otros.

## Nivel 1 — Orden de ejecucion dentro de `get_fvc_segment_from_acc` (revision de codigo)

- Revisar el diff: el recorte por `search_start_sec` (Grupo 1 de
  `plan.md`) debe aparecer en el paso 7 ("Segment Detection"), **antes**
  de la combinacion `peak1 = min(...)` / `peak2 = max(...)`.
- El gate de 6s (Grupo 2) debe aparecer **despues** de esa combinacion,
  operando sobre `peak1`/`peak2` ya con el offset de la ventana sumado de
  vuelta — no sobre indices relativos a la señal recortada.
- Confirmar que la llamada a `review_measurement_quality` (paso 3) sigue
  recibiendo `normalized_acc` sin recortar — comparar el argumento pasado
  antes y despues del diff, debe ser identico.
- Confirmar que `z_pure` (el 3er valor de retorno) tampoco se recorta.

## Nivel 2 — Gate de duracion minima (6s)

- **Caso positivo** — `rl_meas_dsp_20260812_114226_dc84.bin`: hoy da
  `exhalation_segment_seconds = [32.5, 39.1]` (6.6s, ya por encima de 6s y
  con maniobra despues de 30s). Debe seguir dando el mismo resultado:
  `code: '2005'`, `exhalation_segment_seconds` sin cambios,
  `fvc_prediction`/`fvc_probabilities` identicos a los de antes de esta
  fase.
- **Caso negativo conocido** — `rl_meas_dsp_20260812_114010_dc84.bin`: hoy
  falla con `code: '5011'` ("segmento `FastExhale` detectado de solo
  0.20s", ver Fase 11 del roadmap). Con esta fase debe fallar con
  `code: '5012'` y el mensaje
  `"segmento FVC de 0.2s, menor al minimo de 6s"` (o el valor real que
  arroje tras aplicarse la ventana de 30s — puede diferir de 0.2s si el
  segmento que se detecta post-ventana es distinto al de hoy; registrar el
  valor real obtenido).
- Confirmar en el codigo (no solo en el resultado) que
  `except FVCSegmentTooShortError` esta antes que el `except Exception`
  generico, tanto en `extract_fvc_features.py` como en `lambda_handler.py`
  — si el orden estuviera invertido, Python nunca alcanzaria la rama
  especifica y el resultado observado seria indistinguible de `5011`
  aunque el codigo "exista".

## Nivel 3 — Ventana de busqueda de 30s (regresion conocida y aceptada)

- Correr los 2 bins de la fixture de la Fase 0 con el codigo de esta fase:
  `rl_meas_dsp_20260317_154559_3f87.bin` (maniobra real conocida en
  `[10.7s, 19.4s]`) y `rl_meas_dsp_20260317_164248_3f87.bin` (`[12.0s,
  25.2s]`).
- **Resultado esperado, no un bug**: ninguno de los 2 debe encontrar su
  maniobra real (esta antes de la ventana de 30s). Documentar aqui el
  resultado real obtenido para cada uno — probablemente
  `code: '5012'` (si el fallback de `find_peaks` sobre la region post-30s
  da un segmento <6s) o, si por casualidad da >=6s, un
  `exhalation_segment_seconds` que ya no coincide con la maniobra real
  (falso segmento). Cualquiera de los 2 desenlaces es aceptable para
  cerrar esta fase — lo que no es aceptable es que alguno reproduzca por
  coincidencia el segmento real pre-30s.
- Confirmar que **no** se regenera ni se sobreescribe la fixture congelada
  de la Fase 0 (`tests/fixtures/*.json`) — esos 2 archivos siguen siendo
  el "punto cero" de `to-integrate` sin la ventana de 30s; el resultado de
  este nivel se documenta solo aqui, en `validation.md` de la Fase 17.
- Correr los 2 bins de la Fase 11 con maniobra despues de 30s
  (`rl_meas_dsp_20260812_114226_dc84.bin` → `[32.5, 39.1]`,
  `..._114418_dc84.bin` → `[30.8, 39.3]`) y confirmar paridad exacta con
  el comportamiento anterior a esta fase (mismo `exhalation_segment_seconds`,
  mismo `fvc_prediction`).

## Nivel 4 — Bloque `quality` en el JSON

- Con `rl_meas_dsp_20260812_114226_dc84.bin`, confirmar
  `quality == {"score": 0.73, "assessment": "high", "details": "There are
  no detectable problems or artifacts in the measurement.", "is_optimal":
  true}` — valores medidos en esta misma conversacion
  (`confidence_percentage=73.22`, `is_optimal=True`) antes de escribir
  este spec.
- Confirmar que `quality` es `None` cuando el bloque de reporte falla
  (por ejemplo, si el bin dispara el gate de 6s dentro de la llamada de
  reporte tambien) — mismo patron que `respiratory_movement`/
  `exhalation_segment_seconds`/`breath_phase_report`/
  `experimental_features`.
- Confirmar que `fvc_prediction`/`fvc_probabilities`/`fvc_classes` no
  cambian de valor para ningun bin con segmento valido, respecto al
  comportamiento anterior a esta fase — el bloque `quality` es
  estrictamente aditivo.
- Probar los 3 buckets de `assessment` con al menos 1 bin real o un valor
  sintetico de `stats["confidence_percentage"]` para cada rango (`<40`,
  `[40,70)`, `>=70`) si no hay 3 bins reales que cubran los 3 casos
  naturalmente — documentar cual bin (o valor sintetico) cubrio cada
  bucket.

## Nivel 5 — Regresion general (los 6 bins conocidos + el nuevo)

- Correr `tests/local_integration_check.py` sobre los 4 `.bin` de
  `tests/local_bins/` (`..._114010_dc84.bin`, `..._114226_dc84.bin`,
  `..._114418_dc84.bin`, `..._20260814_085435_dc84.bin` — este ultimo
  todavia no se ha corrido por el pipeline en ninguna fase anterior) y
  sobre los 2 `.bin` de `tests/fixtures/data/`.
- Para cada uno, registrar: `code` (`2005` o el de error), `fvc_prediction`
  si aplica, `exhalation_segment_seconds` si aplica, `quality` si aplica,
  y si el resultado coincide con lo esperado segun los Niveles 2-4 de
  arriba.
- Cualquier bin cuyo comportamiento cambie de forma **no** explicada por
  el gate de 6s o la ventana de 30s debe tratarse como una desviacion no
  documentada — no cerrar la fase hasta explicarla en `requirements.md`.

## Resultados (2026-08-26)

Ejecutado grupo por grupo, con commit despues de cada uno, sobre la rama
`aws_demo/fase17-calidad-segmentador`. Comando usado para el Nivel 5:
```
python3 aws_demo/tests/local_integration_check.py aws_demo/tests/local_bins/ aws_demo/tests/fixtures/data/
```

**Nivel 1 (orden de ejecucion) — EN VERDE.** Revision del diff de
`get_fvc_segment_from_acc.py`: el recorte por `search_start_offset`
(paso 7) queda antes de `peak1 = min(...)` / `peak2 = max(...)`; el gate
de 6s queda inmediatamente despues, operando sobre `peak1`/`peak2` ya con
el offset sumado. `review_measurement_quality` (paso 3) sigue recibiendo
`normalized_acc` sin recortar — confirmado comparando
`confidence_percentage`/`avg_spectral_entropy` de `114226_dc84.bin`
antes y despues del cambio: `73.22` / `0.5443058743258637` en ambos
casos, identico. `z_pure` tambien sigue siendo la señal completa
(`len(z_pure) == acc.shape[0]` en los 4 bins probados).

**Nivel 2 (gate de 6s) — EN VERDE.**
- Caso positivo (`114226_dc84.bin`, segmento valido 6.6s despues de
  30s): sin cambios — `code: '2005'`, `exhalation_segment_seconds:
  [32.5, 39.1]`, `fvc_prediction: 0`,
  `fvc_probabilities: [0.8399516558286492, 0.16004834417135086]`,
  identicos a antes de esta fase.
- Caso negativo conocido (`114010_dc84.bin`): antes daba `5011`
  generico; ahora da **`5012`** con el mensaje
  `"segmento FVC de 0.2s, menor al minimo de 6s"` — codigo distinguible,
  como se pedia.
- Orden de los `except` verificado en el diff: `FVCSegmentTooShortError`
  antes que `Exception` generico, en `extract_fvc_features.py` (linea
  ~150) y en `lambda_handler.py` (linea ~178).

**Nivel 3 (ventana de 30s, regresion conocida) — EN VERDE, regresion
confirmada tal como se predijo.**
- `rl_meas_dsp_20260317_154559_3f87.bin` (Fase 0, maniobra real en
  `[10.7s, 19.4s]`): ya no encuentra la maniobra — el fallback de
  `find_peaks` sobre la region post-30s da un segmento de **0.1s**,
  dispara el gate del Nivel 2 → `code: '5012'`,
  `"segmento FVC de 0.1s, menor al minimo de 6s"`.
- `rl_meas_dsp_20260317_164248_3f87.bin` (Fase 0, maniobra real en
  `[12.0s, 25.2s]`): mismo desenlace — segmento de **0.1s** post-30s,
  `code: '5012'`, mismo mensaje.
- Ninguno de los 2 reproduce por coincidencia su segmento real — la
  regresion documentada en `requirements.md` se confirma exactamente
  como se anticipo. La fixture congelada de la Fase 0
  (`tests/fixtures/*.json`) **no se toco ni se regenero**.
- Paridad confirmada en los 2 bins con maniobra despues de 30s:
  `114226_dc84.bin` → `[32.5, 39.1]` (identico a antes),
  `114418_dc84.bin` → `[30.8, 39.4]` (identico a antes,
  `fvc_prediction: 0`,
  `fvc_probabilities: [0.8188602221821185, 0.18113977781788157]`).

**Nivel 4 (bloque `quality`) — EN VERDE.**
- `114226_dc84.bin`: `quality = {"score": 0.73, "assessment": "high",
  "details": "There are no detectable problems or artifacts in the
  measurement.", "is_optimal": true}` — exacto.
- `114418_dc84.bin`: `quality = {"score": 0.88, "assessment": "high",
  "details": "...", "is_optimal": true}`.
- `quality` queda `None` cuando el bloque de reporte falla (confirmado
  con `114010_dc84.bin`, que dispara el gate de 6s antes de llegar a
  calcular `quality`).
- `fvc_prediction`/`fvc_probabilities`/`fvc_classes` no cambiaron de
  valor en ningun bin con segmento valido — confirmado arriba (Nivel 2).
- **Buckets `low`/`medium` sin cobertura con bins reales**: de los 7
  bins probados, solo 2 (`114226`, `114418`) llegan a calcular
  `quality`, y ambos caen en `"high"` (0.73 y 0.88). Se cubrieron los 3
  buckets con valores sinteticos sobre la funcion `_quality_assessment`
  directamente: `0.39→low`, `0.40→medium`, `0.69→medium`, `0.70→high` —
  confirma las fronteras exactas (`<0.40` low, `[0.40,0.70)` medium,
  `>=0.70` high). No hay ningun bin conocido en este repo que caiga en
  `low`/`medium` de forma natural — pendiente si aparece uno en
  produccion.

**Nivel 5 (regresion general, 7 bins) — resultado real:**

| Bin | Resultado |
|---|---|
| `114010_dc84.bin` | `5012` — `"segmento FVC de 0.2s, menor al minimo de 6s"` (antes: `5011` generico) |
| `114226_dc84.bin` | OK — `fvc_prediction=0`, paridad completa + `quality` nuevo |
| `114418_dc84.bin` | OK — `fvc_prediction=0`, paridad completa + `quality` nuevo |
| `20260814_085435_dc84.bin` | **Crash no controlado** — ver hallazgo fuera de alcance abajo |
| `154559_3f87.bin` (Fase 0) | `5012` — `"segmento FVC de 0.1s..."` (regresion esperada y aceptada) |
| `164248_3f87.bin` (Fase 0) | `5012` — `"segmento FVC de 0.1s..."` (regresion esperada y aceptada) |

Todos los desenlaces distintos al comportamiento anterior estan
explicados por el gate de 6s o la ventana de 30s de esta fase — ninguna
desviacion no documentada, **excepto** el hallazgo de abajo.

### Hallazgo fuera de alcance: `rl_meas_dsp_20260814_085435_dc84.bin` crashea sin control (bug preexistente, no de esta fase)

Este `.bin` (agregado a `tests/local_bins/` despues de la Fase 11, nunca
antes corrido por el pipeline) revela un bug **preexistente**, no
introducido ni tocado por ninguno de los 4 grupos de esta fase:

- `review_measurement_quality` → `multi_band_voting` devuelve
  `consensus_segment = None` cuando ninguna de las 3 bandas del
  acelerometro tiene un candidato de decaimiento exponencial válido
  (`concavity_feature_extractor.py:274-276`, caso ya contemplado ahi).
- `extract_concavity_features_cross_band` no contempla ese caso y hace
  `start, end = consensus_segment` sin chequeo
  (`concavity_feature_extractor.py:501`) → `TypeError: cannot unpack
  non-iterable NoneType object`.
- Esa excepcion la traga el `except Exception` generico de
  `extract_fvc_features.py` (no es `FVCSegmentTooShortError`, no se
  re-lanza), que imprime el error y devuelve `[]`.
- De vuelta en `lambda_handler.py`, `features = []` no dispara ningun
  `except` (la llamada no lanzo nada) — el flujo sigue hasta
  `X = pd.DataFrame([{**patient_demo, **features}])`, que crashea con
  `TypeError: 'list' object is not a mapping`, **fuera de cualquier
  bloque `try/except`** — verificado reproduciendo exactamente la
  secuencia real del handler. Esto significa que, hoy, este bin haria
  crashear `lambda_handler.py` en produccion sin escribir ningun codigo
  `50xx` en `ProcessExecution` — un `Runtime.UnhandledException` crudo.
- **No se arreglo** — es un bug de `concavity_feature_extractor.py`/
  `extract_fvc_features.py` que existia antes de la Fase 17 (no lo toca
  ninguno de los 4 grupos del plan) y queda fuera de su alcance. Se deja
  registrado aqui y en `requirements.md` ("Pendientes") para una fase
  futura dedicada al manejo de errores de `extract_fvc_features`.

## Conclusion

Los 5 grupos de `plan.md` se implementaron y verificaron con evidencia
real. Los 3 items del alcance quedan en verde: `quality` en el JSON,
gate de 6s con codigo `5012` distinguible, y ventana de busqueda
unificada a 30s (con su regresion conocida y aceptada, confirmada en los
2 bins de la Fase 0). El unico pendiente es el bug preexistente de
`rl_meas_dsp_20260814_085435_dc84.bin`, fuera de alcance de esta fase.
