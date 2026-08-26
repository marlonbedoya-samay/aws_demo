# requirements.md — Fase 18: Error controlado cuando MANGO no encuentra bandas validas

> Fase 18 del roadmap de `aws_demo` (ver `../roadmap.md`). Se apoya en
> `../mission.md` (nunca tocar `to-integrate/` ni `model-fvc-sad/`, solo
> lectura). Sigue a la Fase 17 (ya mergeada a `aws_demo/integracion-directa`),
> cuyo `validation.md` (`specs/2026-08-26-calidad-segmentador/validation.md`,
> "Hallazgo fuera de alcance") documento este bug sin arreglarlo. Fase corta y
> dedicada — un solo problema.

## Contexto

Corriendo `rl_meas_dsp_20260814_085435_dc84.bin` (Fase 17, Grupo 5) se
encontro que `lambda_handler.py` crashea **sin ningun codigo `50xx`
controlado** — un `Runtime.UnhandledException` crudo, no un error escrito en
`ProcessExecution`. Cadena real (reproducida y verificada en la Fase 17):

1. `get_fvc_segment_from_acc` (paso 3) llama a `review_measurement_quality`
   (`review_measurement_quality.py:66-68`).
2. Ahi, `extractor.multi_band_voting(band_candidates)`
   (`review_measurement_quality.py:59`) devuelve
   `consensus_segment = None` cuando **ninguna** de las 3 bandas del
   acelerometro tiene un candidato de decaimiento exponencial valido —
   caso ya contemplado explicitamente en
   `concavity_feature_extractor.py:274-276`
   (`if not best_per_band: return None, {'n_bands_detected': 0}`).
3. La linea siguiente, `extractor.extract_concavity_features_cross_band(...)`
   (`review_measurement_quality.py:61`), **no chequea ese caso** y hace
   `start, end = consensus_segment` sin guardia
   (`concavity_feature_extractor.py:501`) →
   `TypeError: cannot unpack non-iterable NoneType object`.
4. `review_measurement_quality.py` no tiene ningun `try/except` alrededor de
   esas llamadas — la excepcion sube cruda a traves de
   `get_fvc_segment_from_acc` (que tampoco la atrapa) hasta
   `extract_fvc_features.py`, donde el `except Exception` generico
   (`extract_fvc_features.py:155-157`) la traga e imprime el error, pero
   devuelve `[]` en vez de re-lanzar (no es `FVCSegmentTooShortError`, no
   tiene un `except` especifico que la deje pasar).
5. De vuelta en `lambda_handler.py`, `features = []` no dispara ningun
   `except` (la llamada no lanzo nada visible ahi) — el flujo sigue hasta
   `X = pd.DataFrame([{**patient_demo, **features}])`
   (`lambda_handler.py`, tras el bloque de extraccion), que crashea con
   `TypeError: 'list' object is not a mapping`, **fuera de cualquier
   `try/except`** — sin escribir ningun codigo en `ProcessExecution`.

**El otro sitio que usa el mismo patron no esta roto**:
`extract_fvc_features.py` (lineas ~110-145) corre su propia instancia de
MANGO sobre el segmento acustico (no el acelerometro) — llama a
`extractor.multi_band_voting(...)` y
`extractor.extract_concavity_features_cross_band(...)` igual que
`review_measurement_quality.py`, y **podria** pegar el mismo `TypeError` si
`consensus_segment` sale `None` ahi tambien. Pero ese bloque ya tiene su
propio `try/except Exception` local (lineas 141-145) que atrapa cualquier
error, imprime `"🥭❌ Error while estimating mango"` y sigue sin esas
features Mango-acusticas — degrada con gracia, no crashea el resto de
`extract_fvc_features`. **No hace falta tocarlo.**

## Alcance

Un solo cambio, aditivo, siguiendo exactamente el patron que la Fase 17 uso
para `FVCSegmentTooShortError`/`5012`:

- **Excepcion nueva**: `MangoConsensusNotFoundError(Exception)`, definida en
  `review_measurement_quality.py` (el archivo donde se detecta y se lanza —
  mismo criterio que `FVCSegmentTooShortError`, definida en
  `get_fvc_segment_from_acc.py`, el archivo donde se lanza).
- **Guard**: en `review_measurement_quality.py`, inmediatamente despues de
  `consensus_segment, voting_info = extractor.multi_band_voting(band_candidates)`
  (linea 59 actual) y **antes** de
  `extractor.extract_concavity_features_cross_band(...)` (linea 61 actual):
  ```python
  if consensus_segment is None:
      raise MangoConsensusNotFoundError(
          "ninguna banda del acelerometro tiene un candidato MANGO valido -- "
          "no se puede calcular la calidad de la medicion"
      )
  ```
- **Propagacion**: la excepcion sube sola a traves de
  `get_fvc_segment_from_acc` (sin `try/except` ahi, igual que hoy con
  `FVCSegmentTooShortError` — no hace falta tocar ese archivo).
  `extract_fvc_features.py` agrega `except MangoConsensusNotFoundError: raise`
  junto al `except FVCSegmentTooShortError: raise` ya existente, ambos antes
  del `except Exception` generico. `lambda_handler.py` agrega
  `except MangoConsensusNotFoundError as e:` junto al
  `except FVCSegmentTooShortError as e:` ya existente, ambos antes del
  `except Exception as e:` generico que sigue dando `5011`.
- **Codigo de error**: `5013` (propuesto por el agente — siguiente libre
  despues de `5002`/`5010`/`5011`/`5012`).
- **Mensaje**: el texto de la excepcion (`str(e)`) tal cual, mismo patron
  que `5012`.

### Decision: abortar (no hay fallback en esta fase)

Cuando ninguna banda tiene candidato MANGO valido, la medicion **aborta**
con el codigo `5013` — no hay prediccion, igual que `5011`/`5012`. Decision
por defecto pedida explicitamente por el usuario ("lo minimo para no
crashear"). Se evaluo la alternativa de un fallback (dejar que la
segmentacion/prediccion sigan sin el bloque MANGO, ya que el eje de menor
entropia — `min_entropy_axis` — se calcula ANTES de MANGO y no depende de
el) y se descarto por alcance: esta fase es chica y dedicada a un solo
problema (evitar el crash sin control); explorar si la prediccion puede
sobrevivir sin calidad MANGO queda para una fase futura, si se decide que
vale la pena.

## Fuera de alcance de esta fase

- No se toca `concavity_feature_extractor.py` — el guard vive en el
  llamador (`review_measurement_quality.py`), no en la utilidad compartida.
  `extract_fvc_features.py` (el otro llamador) ya degrada bien por su propio
  `try/except`, sin cambios.
- No se implementa ningun fallback — la medicion aborta, sin excepcion.
- No cambia `fvc_prediction`/`fvc_probabilities`/`fvc_classes` para ningun
  bin cuyo MANGO si encuentre candidatos en al menos 1 banda.
- No toca `to-integrate/` ni `model-fvc-sad/`.
- No implementa el codigo todavia en esta entrega de spec — solo
  `plan.md`/`requirements.md`/`validation.md`.

## Entregables

- `aws_demo/specs/2026-08-26-error-mango-sin-bandas/` (`plan.md`,
  `requirements.md`, `validation.md`, este archivo).
- Rama `aws_demo/fase18-error-mango-sin-bandas`, desde
  `aws_demo/integracion-directa` **ya con la Fase 17 mergeada** (mergeada y
  confirmada antes de crear esta rama, para tener disponibles el bin de
  reproduccion `rl_meas_dsp_20260814_085435_dc84.bin` y el patron
  `FVCSegmentTooShortError`/`5012` a replicar).
- (Ejecucion posterior, fuera de esta entrega): cambios en
  `review_measurement_quality.py`, `extract_fvc_features.py`,
  `lambda_handler.py`, y los resultados reales en `validation.md`.

## Decisiones tomadas (registro)

| Decision | Eleccion | Quien / cuando / origen |
|---|---|---|
| Nombre de la excepcion | `MangoConsensusNotFoundError` | Agente, propuesto y confirmado por el usuario en esta conversacion (2026-08-26) |
| Ubicacion del guard | En `review_measurement_quality.py`, justo despues de `multi_band_voting()` — no en `concavity_feature_extractor.py` | Usuario, confirmado explicitamente en esta conversacion (2026-08-26), tras presentarle ambas opciones con sus implicancias |
| Codigo de error | `5013` (siguiente libre despues de `5012`) | Agente, propuesto (mismo patron que `5012` en la Fase 17) |
| Comportamiento al disparar | Abortar con codigo controlado, sin fallback | Usuario, criterio explicito dado en el pedido de esta fase (2026-08-26) — "por defecto abortar... lo minimo para no crashear" |
| `extract_fvc_features.py` (Mango sobre segmento acustico) | No se toca — ya degrada con gracia por su propio `try/except` | Agente, verificado leyendo el codigo (lineas 141-145) |
| Rama y base | `aws_demo/fase18-error-mango-sin-bandas`, desde `aws_demo/integracion-directa` con la Fase 17 ya mergeada (`--no-ff`, mergeada en esta misma conversacion) | Usuario, confirmado explicitamente (2026-08-26) — la rama se recreo despues del merge para tener el bin de reproduccion y el patron real disponibles |

## Pendientes / decisiones abiertas

- Si en produccion aparecen mediciones donde MANGO falla en las 3 bandas
  con frecuencia (no solo este 1 bin conocido), vale la pena revisitar el
  fallback descartado arriba (dejar que la prediccion siga sin calidad
  MANGO) — esta fase solo evita el crash, no optimiza la tasa de mediciones
  utilizables.
