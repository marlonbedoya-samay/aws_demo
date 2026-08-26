# plan.md — Fase 17: Reglas de calidad del autosegmentador

> Grupos de tareas, cada uno con su propio criterio de aceptacion. Ver
> `requirements.md` para el alcance y las decisiones tomadas, y
> `validation.md` para el detalle de cada chequeo mencionado aqui. El
> **orden de los Grupos 1-2 importa**: la ventana de busqueda (Grupo 1)
> debe quedar aplicada antes de medir la duracion minima (Grupo 2), porque
> la regla de 6s se mide sobre `peak1`/`peak2` ya calculados con la
> ventana nueva, no sobre el segmento que se hubiera detectado sin ella.

## Grupo 1 — Ventana de busqueda del autosegmentador (30s)

1.1. Agregar el parametro `search_start_sec=30.0` a la firma de
     `get_fvc_segment_from_acc` (`get_fvc_segment_from_acc.py`), con su
     entrada correspondiente en el docstring (`Args`).
1.2. En el paso 7 ("Segment Detection", lineas 101-108 actuales): recortar
     `moving_variance`/`moving_dynamic_range` desde
     `search_start_offset = int(search_start_sec * fs)` antes de llamar
     `get_fvc_segment` sobre cada una; sumar `search_start_offset` de
     vuelta a los 4 valores que devuelven (`p1_var, p2_var, p1_dr, p2_dr`)
     para que sigan siendo indices absolutos del array completo.
1.3. Confirmar que el paso 3 (`review_measurement_quality`, calculo de
     calidad MANGO/entropia espectral) sigue llamandose con
     `normalized_acc` **completo**, sin aplicar el recorte de 1.2 — no se
     toca esa llamada.
1.4. Confirmar que `z_pure` (el `Returns` de la funcion) sigue siendo la
     señal completa proyectada, no la recortada — no se toca el calculo de
     `z_pure` (pasos 1-5), solo el paso 7.

**Criterio de aceptacion**: con `search_start_sec=30.0` (el default), para
cualquier bin de prueba, ningun candidato a pico (`p1_var`, `p2_var`,
`p1_dr`, `p2_dr`) cae antes de `int(30 * fs)`; `review_measurement_quality`
devuelve exactamente los mismos valores que hoy (mismo input, sin cambios)
para los 6 bins conocidos (2 de Fase 0 + 4 de `tests/local_bins/`).

## Grupo 2 — Gate de duracion minima (6s, sin techo)

2.1. Definir `class FVCSegmentTooShortError(Exception)` al inicio de
     `get_fvc_segment_from_acc.py`.
2.2. Inmediatamente despues de `peak1 = min(p1_var, p1_dr)` /
     `peak2 = max(p2_var, p2_dr)` (lineas 111-112 actuales) y **antes** del
     bloque de expansion opcional (`expand_secs`), agregar:
     ```python
     if (peak2 - peak1) / fs < 6.0:
         raise FVCSegmentTooShortError(
             f"segmento FVC de {(peak2 - peak1) / fs:.1f}s, menor al minimo de 6s"
         )
     ```
     Sin ningun check de maximo (se descarto explicitamente un techo de
     18s — ver `requirements.md`).
2.3. En `extract_fvc_features.py`: importar `FVCSegmentTooShortError` desde
     `fvc_auto_segmenter_module.src.get_fvc_segment_from_acc`; agregar
     `except FVCSegmentTooShortError: raise` **antes** del
     `except Exception as e: ... return []` generico ya existente (lineas
     150-152 actuales) — para que esta excepcion puntual no quede tragada
     junto con los demas errores.
2.4. En `lambda_handler.py`: importar `FVCSegmentTooShortError`; agregar
     `except FVCSegmentTooShortError as e:` **antes** del
     `except Exception as e:` generico ya existente dentro del bloque de
     extraccion de features (lineas 178-182 actuales), escribiendo
     `code: '5012'` con el mensaje real de la excepcion (`str(e)`) —
     mismo patron de escritura a `ProcessExecution` que ya usan `5010`/
     `5011`.
2.5. No modificar el bloque de reporte no bloqueante
     (`lambda_handler.py:210-234`) — su `except Exception` generico ya
     absorbe esta excepcion igual que cualquier otra, dejando los campos
     aditivos en `None` sin escribir codigo. Confirmar en revision de
     codigo que efectivamente no hace falta tocarlo (ver
     `requirements.md`, "Propagacion").

**Criterio de aceptacion**: un bin cuyo segmento (ya con la ventana del
Grupo 1 aplicada) mida menos de 6s hace que `handler()` retorne
`code: '5012'` con el mensaje de duracion real, escrito en
`ProcessExecution` — no crashea sin control, no cae en `5011`. Un bin con
segmento valido (>=6s) no se ve afectado.

## Grupo 3 — Unificar el corte de 25s a 30s

3.1. En `lambda_handler.py`: renombrar `n_25s` → `n_30s`,
     `int(25 * fs)` → `int(30 * fs)` (linea 225 actual), y actualizar los
     comentarios de las lineas 217-223 que mencionan "25s" para que digan
     "30s".
3.2. En `tests/local_integration_check.py`: mismo cambio, mismas
     variables (linea 82 actual y comentarios asociados).
3.3. Grep de verificacion: ninguna ocurrencia hardcodeada de `25` ligada a
     este corte debe quedar en el repo fuera de estos 2 archivos (ya
     confirmado en la investigacion de `requirements.md` que son las
     unicas 2).

**Criterio de aceptacion**: `grep -rn "n_25s\|25 \* fs" aws_demo/` no
devuelve resultados; `breath_phase_report`/`experimental_features` reciben
los primeros 30s en vez de 25s en ambos sitios.

## Grupo 4 — Bloque `quality` en `fvc_result`

4.1. En `lambda_handler.py`, cerca de las demas constantes del modulo,
     agregar `QUALITY_SCORE_LOW_MAX = 0.40`, `QUALITY_SCORE_HIGH_MIN = 0.70`
     y el dict `QUALITY_ASSESSMENT_DETAILS` con las 3 leyendas exactas de
     `requirements.md`.
4.2. En el bloque de reporte (linea 215 actual), capturar el 4o retorno de
     `get_fvc_segment_from_acc` como `quality_info` (hoy `_`); desempaquetar
     `is_optimal, stats, min_entropy_axis = quality_info`.
4.3. Calcular `score = round(stats["confidence_percentage"] / 100, 2)` y el
     `assessment` segun `QUALITY_SCORE_LOW_MAX`/`QUALITY_SCORE_HIGH_MIN`.
4.4. Inicializar `quality = None` junto a los otros 4 campos aditivos
     (antes del `try`); dentro del `try`, poblarlo con
     `{"score": ..., "assessment": ..., "details": QUALITY_ASSESSMENT_DETAILS[assessment], "is_optimal": bool(is_optimal)}`.
4.5. Agregar `'quality': quality` a `fvc_result` (junto a los otros 4
     campos aditivos existentes).

**Criterio de aceptacion**: `fvc_result` tiene 8 keys (las 7 existentes +
`quality`); para `rl_meas_dsp_20260812_114226_dc84.bin`, `quality` sale
`{"score": 0.73, "assessment": "high", "details": "There are no detectable
problems or artifacts in the measurement.", "is_optimal": true}`; `quality`
es `None` si el bloque de reporte falla (mismo patron que los otros 4
campos).

## Grupo 5 — Documentar y validar

5.1. Correr `tests/local_integration_check.py` sobre los 4 `.bin` de
     `tests/local_bins/` (incluyendo `..._20260814_085435_dc84.bin`,
     todavia sin correr por el pipeline) y, por separado, sobre los 2
     `.bin` de `tests/fixtures/data/` — registrar en `validation.md`,
     seccion "Resultados", los comandos exactos y la salida real de cada
     uno (`fvc_prediction` si aplica, `code` de error si aplica,
     `exhalation_segment_seconds`, `quality`).
5.2. Confirmar explicitamente en `validation.md` que los 2 bins de la
     Fase 0 muestran la regresion esperada (documentada en
     `requirements.md`) y que los 2 bins de la Fase 11 con maniobra
     despues de 30s (`..._114226_dc84.bin`, `..._114418_dc84.bin`)
     mantienen paridad con el comportamiento anterior a esta fase.
5.3. Si algo se desvia de `requirements.md` durante la ejecucion,
     documentarlo ahi explicitamente — nunca en silencio (mismo criterio
     que las fases anteriores).

**Criterio de aceptacion**: `validation.md` tiene su seccion "Resultados"
completa, con evidencia real (numeros, mensajes, codigos) para los 6 bins
conocidos — no solo "paso"/"verde" sin datos.
