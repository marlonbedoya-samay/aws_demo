# requirements.md — Fase 17: Reglas de calidad del autosegmentador

> Fase 17 del roadmap de `aws_demo` (ver `../roadmap.md`). Se apoya en
> `../mission.md` (nunca tocar `to-integrate/` ni `model-fvc-sad/`, solo
> lectura) y sigue a la Fase 14 (fix de despliegue, cerrada). Las Fases
> 15-16 quedan pendientes/idea, sin bloquear esta.

## Contexto

Investigacion previa (misma conversacion, sin spec dedicado hasta ahora)
encontro 3 huecos en `get_fvc_segment_from_acc` (modulo de
autosegmentacion de la maniobra FVC, activo desde las Fases 2-9
colapsadas):

1. **La calidad MANGO/entropia espectral se calcula pero se descarta.**
   `get_fvc_segment_from_acc` ya retorna un 4o valor,
   `[is_optimal, stats, min_entropy_axis]` (`get_fvc_segment_from_acc.py:127`),
   con ~35 metricas (`confidence_percentage`, `confidence_label`,
   `avg_spectral_entropy`, R^2 por eje, ratios de concavidad, etc. — ver
   `review_measurement_quality.py`). El unico sitio de produccion que
   llama a esta funcion para el reporte (`lambda_handler.py:215`) lo
   descarta con `p1, p2, _, _ = ...`. Verificado corriendo el pipeline real
   sobre `rl_meas_dsp_20260812_114226_dc84.bin`:
   `is_optimal=True`, `confidence_percentage=73.22`, `confidence_label="Good"`.
2. **No existe control de duracion minima del segmento final.** El unico
   parametro de distancia, `min_dist_sec=4.0` (`get_fvc_segment_from_acc.py:21`),
   se pasa a `scipy.signal.find_peaks(..., distance=...)`
   (`get_fvc_segment.py:6`) — controla la separacion minima entre **picos
   candidatos** dentro de la señal de varianza/rango dinamico, no la
   duracion del segmento final `(peak2 - peak1)`. Tras combinar
   `peak1 = min(p1_var, p1_dr)` / `peak2 = max(p2_var, p2_dr)`
   (`get_fvc_segment_from_acc.py:111-112`) no hay ningun assert ni clamp
   posterior.
3. **El corte de 25s no cubre al autosegmentador.** `n_25s = int(25 * fs)`
   (`lambda_handler.py:225`, duplicado en
   `tests/local_integration_check.py:82`) solo acota la ventana que se le
   pasa a `breath_phase_report`/`experimental_features` (asume respiracion
   normal en los primeros 25s). `get_fvc_segment_from_acc` — tanto la
   llamada real de prediccion (`extract_fvc_features.py:19`) como la de
   reporte (`lambda_handler.py:215`) — busca picos sobre el `acc` completo,
   sin ninguna restriccion de inicio.

## Alcance

Los 3 items son **aditivos**: ninguno cambia `fvc_prediction`,
`fvc_probabilities` ni `fvc_classes` en el camino feliz (segmento valido,
>=6s, con maniobra real despues de 30s).

### 1. Bloque `quality` en `fvc_result` (JSON de salida)

- Se captura el 4o retorno de `get_fvc_segment_from_acc` en
  `lambda_handler.py:215` (hoy `_, _`), dentro del mismo bloque
  `try/except` no bloqueante que ya llena `respiratory_movement` /
  `exhalation_segment_seconds` / `breath_phase_report` /
  `experimental_features`.
- Usa el `confidence_percentage`/`is_optimal` del **gate de acelerometro**
  (`review_measurement_quality`, el que corre dentro de
  `get_fvc_segment_from_acc`) — **no** el `Mango_confidence_*` calculado
  sobre el segmento acustico en `extract_fvc_features.py` (ese sigue
  alimentando al modelo como feature, sin cambios).
- Formato:
  ```json
  "quality": {
    "score": 0.73,
    "assessment": "high",
    "details": "There are no detectable problems or artifacts in the measurement.",
    "is_optimal": true
  }
  ```
- `score = round(stats["confidence_percentage"] / 100, 2)`.
- Constantes nombradas al inicio de `lambda_handler.py`:
  `QUALITY_SCORE_LOW_MAX = 0.40`, `QUALITY_SCORE_HIGH_MIN = 0.70`.
  - `score < 0.40` → `"low"`
  - `0.40 <= score < 0.70` → `"medium"`
  - `score >= 0.70` → `"high"`
- Leyendas (dict editable al inicio del modulo,
  `QUALITY_ASSESSMENT_DETAILS`):
  - `high`: "There are no detectable problems or artifacts in the measurement."
  - `medium`: "The measurement is usable but shows moderate artifacts; interpret results with some caution."
  - `low`: "The measurement shows significant artifacts and may be unreliable; consider repeating it."
- `is_optimal` viaja tal cual (bool), sin combinarlo con el bucket de
  `score` — son 2 señales independientes (una usa solo
  `confidence_percentage`; la otra ademas exige `avg_spectral_entropy < 0.6`
  dentro de `review_measurement_quality`). No se reconcilian.
- `quality` se inicializa en `None` junto a los otros 4 campos aditivos —
  si el bloque `try` falla, `quality` queda `None`, mismo patron ya
  existente.

### 2. Gate de duracion minima (6s)

- Se agrega inmediatamente despues de `get_fvc_segment_from_acc.py:111-112`
  (la combinacion `peak1 = min(...)` / `peak2 = max(...)`), **antes** del
  bloque de expansion opcional (`expand_secs`).
- Regla: `if (peak2 - peak1) / fs < 6.0: raise FVCSegmentTooShortError(...)`.
- **Sin techo superior** — se descarto explicitamente un limite de 18s.
- Mensaje exacto: `f"segmento FVC de {(peak2 - peak1) / fs:.1f}s, menor al minimo de 6s"`.
- Excepcion nueva, `FVCSegmentTooShortError(Exception)`, definida al inicio
  de `get_fvc_segment_from_acc.py`.
- **Propagacion** (decidido explicitamente en esta conversacion, dado que
  `extract_fvc_features.py` hoy traga *cualquier* excepcion con un
  `except Exception` generico y devuelve `[]`,
  `extract_fvc_features.py:150-152`):
  - `extract_fvc_features.py` importa `FVCSegmentTooShortError` y agrega
    `except FVCSegmentTooShortError: raise` **antes** de su
    `except Exception` generico — deja pasar esta excepcion puntual sin
    tragarla, sin cambiar el manejo de ningun otro error.
  - `lambda_handler.py` importa `FVCSegmentTooShortError` y agrega
    `except FVCSegmentTooShortError as e:` **antes** de su
    `except Exception as e:` generico (el que hoy pone `code: '5011'`,
    `lambda_handler.py:178-182`), escribiendo `code: '5012'` con el
    mensaje de duracion real.
  - El bloque de reporte (`lambda_handler.py:210-234`, no bloqueante) no
    necesita cambios: si la misma excepcion se dispara ahi, su
    `except Exception` generico ya existente la absorbe con un
    `logging.warning`, dejando `quality`/`respiratory_movement`/etc en
    `None` — sin escribir codigo. En la practica esto no llega a
    ejecutarse cuando el gate dispara, porque la llamada de
    `extract_fvc_features.py` (linea 176, anterior en `handler()`) ya
    corta la ejecucion con `return` antes de llegar a la linea 210.
- **Codigo de error**: `5012` (propuesto por el agente — siguiente libre
  despues de `5002`/`5010`/`5011`, ya usados en `lambda_handler.py`).

### 3. Unificar el corte a 30s (+ ventana de busqueda del autosegmentador)

- **Renombrar el corte existente** (25s → 30s) en las 2 ocurrencias
  reales, ambas ligadas a `breath_phase_report`/`experimental_features`:
  `lambda_handler.py:225` (`n_25s = int(25 * fs)` → `n_30s = int(30 * fs)`,
  mas los comentarios de las lineas 217-223 que mencionan "25s") y
  `tests/local_integration_check.py:82` (mismo cambio). Confirmado por
  grep: no hay ninguna otra ocurrencia hardcodeada de este corte en el
  repo.
- **Nueva ventana de busqueda del autosegmentador** (decision explicita,
  ver "Regresion conocida y aceptada" abajo): se agrega un parametro
  `search_start_sec=30.0` a `get_fvc_segment_from_acc`. Antes de correr
  `find_peaks` sobre `moving_variance`/`moving_dynamic_range`
  (`get_fvc_segment_from_acc.py:101-108`), esas 2 señales se recortan
  desde `search_start_offset = int(search_start_sec * fs)`; los indices
  que devuelve `get_fvc_segment` sobre la señal recortada se desplazan de
  vuelta sumando `search_start_offset`, para que `peak1`/`peak2` sigan
  siendo indices absolutos sobre el array completo (los mismos que usa
  `segmenter.py` para cortar `internal_mic`).
- `review_measurement_quality` (paso 3 de la funcion, calidad
  MANGO/entropia espectral) **sigue recibiendo `normalized_acc` completo,
  sin ventanear** — evalua la calidad de toda la grabacion, no solo la
  ventana post-30s. Esto es intencional: el bloque 1 de esta fase (quality
  en el JSON) depende de que este calculo no cambie.
- `z_pure` (la señal proyectada que retorna la funcion) tampoco se
  ventanea — sigue siendo la señal completa (uso interno solo por
  `_plot_fvc_results`, que no corre en produccion).

**Regresion conocida y aceptada** (decision explicita del usuario en esta
conversacion, tras mostrarle la evidencia): los 2 bins de la fixture
congelada de la Fase 0 tienen su maniobra real **antes** de 30s —
`rl_meas_dsp_20260317_154559_3f87.bin` en `[10.7s, 19.4s]` y
`rl_meas_dsp_20260317_164248_3f87.bin` en `[12.0s, 25.2s]`
(`tests/fixtures/*.json`, campo `exhalation_segment_seconds`). Con la
ventana de busqueda restringida a 30s, el autosegmentador ya no encuentra
la maniobra real en ninguno de los 2 — cae en el fallback de
`find_peaks` ("Pocos picos detectados, usando maximos globales",
`get_fvc_segment.py:9`) sobre la region posterior a 30s, que probablemente
tambien dispara el gate de 6s (item 2). **Estos 2 bins quedan invalidados
como referencia del autosegmentador para esta fase en adelante** — la
fixture de la Fase 0 sigue siendo valida como "punto cero" de
`to-integrate` sin este cambio, pero no como regresion esperada de la Fase
17. Los 2 bins nuevos usados en la Fase 11
(`rl_meas_dsp_20260812_114226_dc84.bin` en `[32.5s, 39.1s]` y
`..._114418_dc84.bin` en `[30.8s, 39.3s]`) si tienen su maniobra despues
de 30s — para esos 2 se espera paridad completa con el comportamiento
actual.

## Fuera de alcance de esta fase

- No cambia `fvc_prediction`/`fvc_probabilities`/`fvc_classes` para
  ningun bin cuyo segmento sea valido (>=6s, detectado despues de 30s).
- No agrega techo superior de duracion (se evaluo 18s y se descarto).
- No toca los `Mango_confidence_*` que ya alimentan al modelo como
  feature en `extract_fvc_features.py` — esos siguen calculandose sobre
  el segmento acustico, sin cambios.
- No toca `to-integrate/` ni `model-fvc-sad/` — solo lectura.
- No reentrena ni modifica `data/best_model_FVC_only.pkl`.
- No implementa el codigo todavia — esta fase solo produce
  `plan.md`/`requirements.md`/`validation.md`; la implementacion y su
  validacion real quedan para la ejecucion del plan.

## Entregables

- `aws_demo/specs/2026-08-26-calidad-segmentador/` (`plan.md`,
  `requirements.md`, `validation.md`, este archivo).
- Rama `aws_demo/fase17-calidad-segmentador`.
- (Ejecucion posterior, fuera de esta entrega): cambios en
  `get_fvc_segment_from_acc.py`, `extract_fvc_features.py`,
  `lambda_handler.py`, `tests/local_integration_check.py`, y los
  resultados reales documentados en `validation.md`.

## Decisiones tomadas (registro)

| Decision | Eleccion | Quien / cuando / origen |
|---|---|---|
| Umbrales de `score` (`LOW_MAX=0.40`, `HIGH_MIN=0.70`) y las 3 leyendas exactas | Ver seccion "1. Bloque quality" arriba | Usuario, criterio de producto (dado tal cual en esta conversacion, 2026-08-26) |
| `score` usa el `confidence_percentage` del gate de **acelerometro**, no el acustico | `stats["confidence_percentage"] / 100`, 2 decimales | Usuario, explicito en esta conversacion (2026-08-26) |
| Duracion minima del segmento: 6s, sin techo | `if (peak2-peak1)/fs < 6.0: raise ...` | Usuario, criterio clinico del equipo (2026-08-26) — el limite de 18s se evaluo y se descarto explicitamente |
| Codigo de error para el gate de 6s | `5012` (nuevo, distinguible) + re-raise puntual en `extract_fvc_features.py` | Agente, propuesto y confirmado por el usuario en esta conversacion (2026-08-26); alternativa de reusar `5011` descartada |
| Corte de 25s → 30s, unificado en las 2 ocurrencias existentes | `n_25s`/`25 * fs` → `n_30s`/`30 * fs` en `lambda_handler.py` y `tests/local_integration_check.py` | Equipo, unifica el margen ya usado por la fase anterior (Fase 10/11) |
| Los mismos 30s se usan como inicio de la ventana de busqueda del autosegmentador | Restriccion literal dentro de `get_fvc_segment_from_acc` (nuevo parametro `search_start_sec=30.0`) | Usuario, confirmado explicitamente en esta conversacion (2026-08-26) tras revisar el impacto en los 2 bins de la Fase 0 |
| Regresion conocida sobre los 2 bins de la Fase 0 | Aceptada explicitamente, documentada como salvedad de esta fase (no de la Fase 0) | Usuario, esta conversacion (2026-08-26) |
| Rama de trabajo | `aws_demo/fase17-calidad-segmentador`, desde `aws_demo/integracion-directa` (no desde `dev`) | Usuario, esta conversacion (2026-08-26) — `dev` esta desactualizado respecto a las Fases 2-14 |
| Numero de fase | 17 (siguiente libre; 15 y 16 ya estan numeradas como "pendiente"/"idea de futuro") | Agente, siguiendo la convencion del roadmap |

## Pendientes / decisiones abiertas

- No se ha verificado con datos reales de produccion si hay maniobras
  legitimas que ocurran antes de los 30s en bins distintos a los 6 ya
  conocidos (2 de Fase 0 + 4 de `tests/local_bins/`) — si aparece un caso
  asi en produccion, la ventana de busqueda restringida lo perderia
  silenciosamente (cae en el fallback de `find_peaks`, no en un error
  explicito). Fuera de alcance de esta fase; revisitar si se reporta.
- `rl_meas_dsp_20260814_085435_dc84.bin` (agregado a `tests/local_bins/`
  despues de la Fase 11, todavia sin correr por el pipeline) queda como
  candidato natural para `validation.md` de esta fase, ademas de los 4 ya
  conocidos.
- **Hallazgo del Grupo 5, fuera de alcance de esta fase**: corriendo
  `rl_meas_dsp_20260814_085435_dc84.bin` se encontro un bug preexistente
  (no introducido por ninguno de los 4 grupos de esta fase) —
  `extract_concavity_features_cross_band` no maneja el caso en que
  `multi_band_voting` devuelve `consensus_segment=None` (ninguna banda
  del acelerometro tiene candidato valido), lo que termina crasheando
  `lambda_handler.py` **sin ningun codigo `50xx` controlado**
  (`TypeError: 'list' object is not a mapping` fuera de cualquier
  `try/except`, al desempacar `**features` cuando
  `extract_fvc_features` traga el error interno y devuelve `[]`). Ver
  detalle completo en `validation.md`, "Hallazgo fuera de alcance". Se
  documenta y no se arregla — es candidato natural para una fase futura
  dedicada al manejo de errores de `extract_fvc_features`.
