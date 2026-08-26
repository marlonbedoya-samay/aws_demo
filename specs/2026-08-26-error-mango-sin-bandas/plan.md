# plan.md — Fase 18: Error controlado cuando MANGO no encuentra bandas validas

> Grupos de tareas, cada uno con su propio criterio de aceptacion. Ver
> `requirements.md` para el alcance y las decisiones tomadas, y
> `validation.md` para el detalle de cada chequeo mencionado aqui. Fase
> chica — 3 grupos, un solo problema.

## Grupo 1 — Excepcion nombrada y guard en `review_measurement_quality.py`

1.1. Definir `class MangoConsensusNotFoundError(Exception)` al inicio de
     `review_measurement_quality.py` (mismo criterio que
     `FVCSegmentTooShortError` en `get_fvc_segment_from_acc.py`: se define
     en el archivo donde se lanza).
1.2. Inmediatamente despues de
     `consensus_segment, voting_info = extractor.multi_band_voting(band_candidates)`
     (linea 59 actual) y **antes** de
     `extractor.extract_concavity_features_cross_band(...)` (linea 61
     actual), agregar:
     ```python
     if consensus_segment is None:
         raise MangoConsensusNotFoundError(
             "ninguna banda del acelerometro tiene un candidato MANGO valido -- "
             "no se puede calcular la calidad de la medicion"
         )
     ```
1.3. No tocar `concavity_feature_extractor.py` ni el bloque MANGO de
     `extract_fvc_features.py` (lineas ~110-145) — ese ya degrada con
     gracia por su propio `try/except` local, confirmado en
     `requirements.md`.

**Criterio de aceptacion**: reproduciendo con
`rl_meas_dsp_20260814_085435_dc84.bin`, `review_measurement_quality` lanza
`MangoConsensusNotFoundError` con el mensaje exacto de arriba, en vez del
`TypeError: cannot unpack non-iterable NoneType object` de antes.

## Grupo 2 — Propagacion hasta `lambda_handler.py` (codigo `5013`)

2.1. En `extract_fvc_features.py`: importar `MangoConsensusNotFoundError`
     desde
     `src.fvc_auto_segmenter_module.src.review_measurement_quality`; agregar
     `except MangoConsensusNotFoundError: raise` junto al
     `except FVCSegmentTooShortError: raise` ya existente (linea ~150
     actual), ambos **antes** del `except Exception as e: ... return []`
     generico.
2.2. En `lambda_handler.py`: importar `MangoConsensusNotFoundError` desde
     el mismo modulo; agregar
     `except MangoConsensusNotFoundError as e: código '5013'` junto al
     `except FVCSegmentTooShortError as e: código '5012'` ya existente
     (linea ~198 actual), ambos **antes** del `except Exception as e:`
     generico que da `5011` — mismo patron de escritura a
     `ProcessExecution` que ya usan `5010`/`5011`/`5012`.
2.3. No modificar el bloque de reporte no bloqueante de `lambda_handler.py`
     — su `except Exception` generico ya absorbe cualquier excepcion ahi
     (incluida esta), dejando los campos aditivos en `None`, mismo patron
     que `FVCSegmentTooShortError` en la Fase 17.

**Criterio de aceptacion**: `rl_meas_dsp_20260814_085435_dc84.bin` hace que
`handler()` retorne `code: '5013'` con el mensaje real de la excepcion,
escrito en `ProcessExecution` — no crashea sin control, no cae en `5011`.

## Grupo 3 — Documentar y validar

3.1. Correr `tests/local_integration_check.py` sobre
     `rl_meas_dsp_20260814_085435_dc84.bin` (caso negativo) y sobre al
     menos 1 bin valido conocido (`rl_meas_dsp_20260812_114226_dc84.bin` o
     `..._114418_dc84.bin`, caso positivo) — registrar en `validation.md`
     los resultados reales (`code`, mensaje, o `fvc_prediction`/`quality`
     sin cambios).
3.2. Confirmar explicitamente que el caso positivo no cambia en nada
     respecto al comportamiento de la Fase 17 ya mergeada (mismo
     `fvc_prediction`, `fvc_probabilities`, `quality`).
3.3. Si algo se desvia de `requirements.md` durante la ejecucion,
     documentarlo ahi explicitamente — nunca en silencio.

**Criterio de aceptacion**: `validation.md` tiene su seccion "Resultados"
completa, con evidencia real (codigo, mensaje, valores) para ambos casos.
