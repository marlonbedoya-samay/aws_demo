# validation.md — Fase 18: Error controlado cuando MANGO no encuentra bandas validas

> Como verificar el fix antes de cerrar la fase. Los 2 casos (negativo y
> positivo) son obligatorios; ninguno sustituye al otro.

## Caso negativo — `rl_meas_dsp_20260814_085435_dc84.bin`

- **Antes de esta fase** (confirmado en la Fase 17,
  `specs/2026-08-26-calidad-segmentador/validation.md`, "Hallazgo fuera de
  alcance"): `lambda_handler.py` crashea con
  `TypeError: 'list' object is not a mapping`, fuera de cualquier
  `try/except`, sin escribir ningun codigo en `ProcessExecution`.
- **Con esta fase**: debe fallar de forma controlada —
  `code: '5013'`, mensaje
  `"ninguna banda del acelerometro tiene un candidato MANGO valido -- no se
  puede calcular la calidad de la medicion"`.
- Confirmar en el codigo (no solo en el resultado) que
  `except MangoConsensusNotFoundError` esta antes que el `except Exception`
  generico, tanto en `extract_fvc_features.py` como en `lambda_handler.py`
  — si el orden estuviera invertido, el resultado observado volveria a ser
  el crash sin control (o, si `MangoConsensusNotFoundError` heredara mal de
  `Exception`, indistinguible de `5011`).
- Confirmar que `review_measurement_quality.py` lanza
  `MangoConsensusNotFoundError` (no `TypeError`) en el punto exacto donde
  antes crasheaba — revision del traceback real.

## Caso positivo — un bin con MANGO valido en al menos 1 banda

- Usar `rl_meas_dsp_20260812_114226_dc84.bin` y/o
  `..._114418_dc84.bin` (ambos con `is_optimal=True` desde la Fase 17).
- **No debe cambiar nada**: mismo `code: '2005'`, mismo `fvc_prediction`,
  mismas `fvc_probabilities`, mismo `quality` (`score`/`assessment`/
  `is_optimal`) que el resultado ya documentado en
  `specs/2026-08-26-calidad-segmentador/validation.md` — el guard nuevo
  solo se activa cuando `consensus_segment is None`, que no es el caso
  aqui.

## Resultados (2026-08-26)

Ejecutado en 3 grupos, con commit despues de cada uno, sobre la rama
`aws_demo/fase18-error-mango-sin-bandas` (creada desde
`aws_demo/integracion-directa` con la Fase 17 ya mergeada). Comando usado:
```
python3 aws_demo/tests/local_integration_check.py \
  aws_demo/tests/local_bins/rl_meas_dsp_20260814_085435_dc84.bin \
  aws_demo/tests/local_bins/rl_meas_dsp_20260812_114226_dc84.bin \
  aws_demo/tests/local_bins/rl_meas_dsp_20260812_114418_dc84.bin
```

**Caso negativo — `rl_meas_dsp_20260814_085435_dc84.bin` — EN VERDE.**
- Antes de esta fase (Fase 17, verificado): crash con
  `TypeError: 'list' object is not a mapping`, fuera de cualquier
  `try/except`, sin escribir codigo en `ProcessExecution`.
- Con esta fase: falla controlado —
  `code: '5013'`, mensaje
  `"ninguna banda del acelerometro tiene un candidato MANGO valido -- no se
  puede calcular la calidad de la medicion"`. Confirmado replicando la
  secuencia real de `extract_fvc_features` dentro de `handler()` (Grupo 2)
  y de nuevo con `tests/local_integration_check.py` (Grupo 3) — mismo
  mensaje en ambos casos.
- Orden de los `except` verificado en el diff: `MangoConsensusNotFoundError`
  antes que `Exception` generico, tanto en `extract_fvc_features.py` como
  en `lambda_handler.py`.
- `review_measurement_quality.py` lanza `MangoConsensusNotFoundError` (no
  `TypeError`) en el punto exacto donde antes crasheaba — confirmado
  reproduciendo la llamada directa a `get_fvc_segment_from_acc` (Grupo 1).

**Caso positivo — EN VERDE, cero regresion.**
- `rl_meas_dsp_20260812_114226_dc84.bin`: `quality = {"score": 0.73,
  "assessment": "high", "is_optimal": true}` — identico a la Fase 17.
- `rl_meas_dsp_20260812_114418_dc84.bin`: `quality = {"score": 0.88,
  "assessment": "high", "is_optimal": true}` — identico a la Fase 17.
- `git diff` sobre ambos JSON regenerados en
  `tests/local_integration_output/` → **sin cambios, byte-identicos** a lo
  ya comiteado en la Fase 17 — confirma que el guard nuevo no afecta en
  nada al camino feliz (solo se activa cuando `consensus_segment is None`).

**Regresion cruzada — `rl_meas_dsp_20260812_114010_dc84.bin` (Grupo 2 de la
Fase 17) — sigue en verde.** Verificado que sigue dando `code: '5012'`
("segmento FVC de 0.2s...") sin mezclarse con el codigo `5013` nuevo — los
2 gates son independientes y no se pisan entre si.

## Conclusion

Los 3 grupos de `plan.md` se implementaron y verificaron con evidencia
real. El bug documentado en la Fase 17 ("Hallazgo fuera de alcance") queda
resuelto: `rl_meas_dsp_20260814_085435_dc84.bin` ya no crashea sin control
— falla con `code: '5013'` y un mensaje claro, escrito en
`ProcessExecution`, exactamente el mismo patron que `5012`. Ningun bin con
MANGO valido cambio de comportamiento.
