# validation.md — Fase 0: Fixture de referencia

> Como verificar que las 2 fixtures generadas en esta fase son correctas y
> sirven como punto de comparacion confiable para las Fases 2-9 del roadmap
> de `aws_demo`. Los 3 niveles son obligatorios (decision del usuario);
> ninguno sustituye a los otros.

## Nivel 1 — Sanity checks automaticos

Correr sobre cada fixture JSON, antes de aceptarla:

- `response.fs_hz` > 0 y coincide con el `fs` devuelto por `read_bin_file`
  para ese bin.
- `response.model_prediction.prediction` esta en `model.classes_`.
- `response.model_prediction.probabilities` suma 1 (tolerancia `1e-6`) y
  tiene la misma longitud que `model.classes_`.
- `response.exhalation_segment_seconds[0] < response.exhalation_segment_seconds[1]`.
- `response.breath_phase_report.breath_phase_map.matrix` no es `None` (el
  bin siempre trae mic) y `n_acoustic_bins > 0`.
- `response.breath_phase_report.fallback_constant_freq` — si es `true`,
  documentar que el bin elegido tuvo menos de 3 picos detectados (no es un
  error, pero cambia como se lee `f_inst_hz`).
- `response.experimental_features` — dividido en dos sub-checks de paridad
  independientes (ver `requirements.md`, "Bloqueo de datos — rama de
  ciclos..." para el detalle completo, 2026-08-12):
  - **Paridad sobre segmento FVC / modelo — EN VERDE**, cubierta por los 2
    bins actuales (algoritmo original, sin el corte de 25s — ver abajo):
    - Si `cycle_mask.n_valid_cycles < 3`: debe existir la clave `error` en
      vez de fallar en silencio — comportamiento esperado documentado en
      `GLOBAL_JSON_RESPONSE.md`, no un bug. Cubierto por
      `rl_meas_dsp_20260317_164248_3f87.bin` (`n_valid_cycles=0`).
    - Si `n_valid_cycles >= 3`: `ffrac_hi.value` y `plv.value` no son
      `None`; `harB_correlation_std.value` puede ser `None` (con su propio
      `error`) si no hay suficientes ciclos "footprintable" — documentar
      cual caso aplico a cada bin. Cubierto por
      `rl_meas_dsp_20260317_154559_3f87.bin` (`n_valid_cycles=5`, las 3
      metricas con valor real).
  - **Paridad de la rama de ciclos sobre respiracion normal** (corte de
    25s de `to-integrate/main.py` L65-66) — **PENDIENTE**, por 2 razones
    independientes: (1) los 2 bins actuales son maniobra FVC pura, sin
    seccion de respiracion normal real que el corte pueda aislar; (2)
    `generate_fixture.py` no adopta ese corte todavia — al probarlo aparte
    (sin persistir) los resultados no son un simple "0 en ambos codigos":
    `154559` baja de 5 a 2 ciclos validos, y `164248` sube a 4 pero
    crashea al calcular `ffrac_hi` por un desface de 1 muestra entre `acc`
    y `mic` al truncar ambos arrays con el mismo limite. Bloqueado hasta
    contar con bins que incluyan una seccion real de respiracion en reposo
    Y con una decision aparte sobre como truncar `acc`/`mic` de forma
    consistente. No se puede poner en verde con la fixture actual.

## Nivel 2 — Determinismo

- Correr el script generador **2 veces** sobre el mismo bin, sin cambiar
  nada (mismo entorno, mismo input).
- Comparar los dos JSON resultantes campo por campo:
  - Campos categoricos/enteros (`prediction`, `n_acoustic_bins`, etc.):
    igualdad exacta.
  - Campos numericos de punto flotante: `np.allclose(rtol=1e-6, atol=1e-9)`.
- Si aparece una diferencia:
  - Identificar el modulo responsable (candidatos conocidos: `EMD-signal`
    si algun modo usa variantes con ruido añadido tipo EEMD;
    `ConcavityFeatureExtractor`/MANGO si su `voting_strategy` tiene algun
    componente aleatorio; cualquier uso de `np.random` sin semilla fija).
  - Decidir explicitamente: fijar semilla en el script generador, o aceptar
    la fixture con una tolerancia declarada **dentro del propio
    `validation.md`** (nunca silenciosamente).

## Nivel 3 — Revision manual / visual

- Generar, para cada bin, las mismas 5 graficas que ya trae
  `to-integrate/main.py`: espectrograma del mic interno, acelerometria de 3
  ejes, `z_perpendicular`, mapa de fase respiratoria, tasa respiratoria.
- Una persona revisa que:
  - El segmento `FastExhale` (`p1`/`p2`) marcado cae sobre una exhalacion
    forzada real, no a mitad de una respiracion normal.
  - El mapa de fase respiratoria tiene una forma coherente (inhalacion vs
    exhalacion diferenciables), no ruido puro.
  - La tasa respiratoria filtrada (linea azul) esta en un rango fisiologico
    plausible (~8-30 bpm), salvo que `fallback_constant_freq` este activo
    y se documente por que.
- Se registra quien aprobo y cuando en la seccion "Resultados" de este
  archivo.

## Como se usa esta fixture en fases posteriores

- Las Fases 2 a 6 comparan su salida intermedia (decode, features FVC,
  prediction/probabilities, `breath_phase_report`, `experimental_features`)
  contra la seccion correspondiente de esta fixture, campo por campo, con
  la misma tolerancia numerica usada en el Nivel 2 de este documento.
- Si una fase posterior cambia legitimamente el resultado (por una
  correccion real del pipeline, no un bug de portado), la fixture se
  **regenera** con el mismo script y vuelve a pasar por los 3 niveles de
  este documento — nunca se edita el JSON a mano.

## Resultados (2026-08-12, corridas reales contra las fixtures congeladas en `aws_demo/tests/fixtures/`)

### Bin 1 — `rl_meas_dsp_20260317_154559_3f87.bin`

- **Sanity checks (Nivel 1): EN VERDE.**
  - `fs_hz=10 > 0`.
  - `model_prediction.prediction=0`, esta en `model.classes_=[0, 1]`.
  - `probabilities=[0.6758240032110626, 0.3241759967889376]`, suma
    `1.0000000000000002` (dentro de tolerancia `1e-6`), longitud 2 == 2.
  - `exhalation_segment_seconds=[10.7, 19.4]`, `p1 < p2`.
  - `breath_phase_map` no es `None`, `n_acoustic_bins=10`.
  - `fallback_constant_freq=False`.
  - `experimental_features`: paridad FVC/modelo cubierta —
    `n_valid_cycles=5` (>=3), `ffrac_hi.value=0.6084940410207704`,
    `plv.value=0.20755976915810118`,
    `harB_correlation_std.value=0.10893135473096979` (los 3 con valor
    real, ninguno cayo en su propio `error`). Paridad rama respiracion
    normal: PENDIENTE (bloqueo de datos + doble desviacion, ver
    `requirements.md`, "Bloqueo de datos").
- **Determinismo (Nivel 2): EN VERDE.** 2 corridas del generador sobre el
  mismo bin, mismo entorno; comparacion campo por campo (recursiva sobre
  el JSON completo, `np.allclose(rtol=1e-6, atol=1e-9)` para floats):
  **0 diferencias encontradas**.
- **Revision manual (Nivel 3): EN VERDE.** Graficas revisadas
  (`aws_demo/tests/fixtures/plots/rl_meas_dsp_20260317_154559_3f87.png`) —
  **aprobado por: marlonbedoya-samay — fecha: 2026-08-12**.

### Bin 2 — `rl_meas_dsp_20260317_164248_3f87.bin`

- **Sanity checks (Nivel 1): EN VERDE.**
  - `fs_hz=10 > 0`.
  - `model_prediction.prediction=0`, esta en `model.classes_=[0, 1]`.
  - `probabilities=[0.684330560913864, 0.31566943908613615]`, suma
    `1.0000000000000002`, longitud 2 == 2.
  - `exhalation_segment_seconds=[12.0, 25.2]`, `p1 < p2`.
  - `breath_phase_map` no es `None`, `n_acoustic_bins=10`.
  - `fallback_constant_freq=False` (nota: este bin si emite el aviso de
    consola `"Pocos picos detectados, usando maximos globales"` durante la
    deteccion de picos de MANGO/segmentacion — una señal distinta a
    `fallback_constant_freq`, que en este caso quedo en `False`).
  - `experimental_features`: paridad FVC/modelo cubierta —
    `n_valid_cycles=0` (<3), clave `error` presente:
    `"fewer than 3 valid cycles (0) — no feature computed"` (comportamiento
    esperado, no un bug). Paridad rama respiracion normal: PENDIENTE
    (bloqueo de datos + doble desviacion, ver `requirements.md`, "Bloqueo
    de datos").
- **Determinismo (Nivel 2): EN VERDE.** 2 corridas, misma comparacion
  campo por campo: **0 diferencias encontradas**.
- **Revision manual (Nivel 3): EN VERDE.** Graficas revisadas
  (`aws_demo/tests/fixtures/plots/rl_meas_dsp_20260317_164248_3f87.png`) —
  **aprobado por: marlonbedoya-samay — fecha: 2026-08-12**.

### Reproducibilidad tras la reestructura del repo (2026-08-12)

Los valores de `model_prediction`, `exhalation_segment_seconds`,
`breath_phase_report` y `experimental_features` de ambos bins coinciden
exactamente con los reportados en la corrida original del Grupo 2 (antes
de mover los `.bin` de `to-integrate/data/` a
`aws_demo/tests/fixtures/data/`) — la reestructura de rutas no cambio
ningun resultado cientifico, solo la ubicacion fisica de los archivos de
entrada.
