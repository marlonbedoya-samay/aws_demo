# plan.md — Fase 0: Fixture de referencia

> Grupos de tareas grandes (4), cada uno con su propio criterio de
> aceptacion. Ver `requirements.md` para el alcance y `validation.md` para
> el detalle de cada chequeo mencionado aqui.

## Grupo 1 — Entorno y seleccion final de los bins

1.1. Preparar un entorno Python 3.10 local (venv o equivalente) con las
     dependencias necesarias para correr el pipeline de `to-integrate`
     (incluye `mahotas`, ver `tech-stack.md`), sin instalar ni modificar
     nada dentro de `to-integrate/` o `model-fvc-sad/`.

1.2. Decodificar los 2 `.bin` candidatos (`requirements.md`) con
     `read_bin_file` + `get_fvc_segment_from_acc` y revisar su quality
     check (`is_optimal`). Sustituir cualquier candidato que no pase, por el
     siguiente disponible en `FVC_bin_testing/`, documentando el cambio en
     `requirements.md`.

**Criterio de aceptacion**: el entorno instala sin error; quedan 2 bins
finales confirmados, cada uno con su segmento `FastExhale` pasando el
quality check (o, si no pasa ninguno disponible, decision explicita
documentada de por que se acepta uno que no pasa).

## Grupo 2 — Generar el global_json_response por cada bin

2.1. Escribir el script generador (`aws_demo/tests/fixtures/generate_fixture.py`
     o ubicacion equivalente) que reimplementa el flujo de
     `to-integrate/main.py` como funcion reusable: decode -> features FVC ->
     modelo SAD -> `respiratory_movement` -> `breath_phase_report` ->
     `experimental_features` -> ensamblar el dict `global_json_response`,
     usando la demografia acordada (187cm/84kg).

2.2. Correr el script sobre los 2 bins finales.

**Criterio de aceptacion**: el script corre sin excepciones sobre ambos
bins y produce un dict con las 6 claves esperadas bajo `response`
(`fs_hz`, `model_prediction`, `respiratory_movement`,
`exhalation_segment_seconds`, `breath_phase_report`,
`experimental_features`).

## Grupo 3 — Congelar la fixture y verificar que es usable como referencia

3.1. Serializar cada `global_json_response` a JSON (mismo `_json_default`
     que usa `to-integrate/main.py`) bajo `aws_demo/tests/fixtures/`.

3.2. Correr los 3 niveles de verificacion de `validation.md` (sanity checks
     automaticos, determinismo re-corriendo 2 veces por bin, revision
     manual/visual de las 5 graficas) y registrar el resultado de cada uno
     ahi mismo, en la seccion "Resultados".

**Criterio de aceptacion**: 2 fixtures JSON congeladas, con los 3 niveles de
`validation.md` en verde (o con sus excepciones documentadas explicitamente,
nunca en silencio) y evidencia registrada de quien aprobo la revision
manual y cuando.

## Grupo 4 — Documentar

4.1. Anadir un `README.md` corto en `aws_demo/tests/fixtures/` que explique,
     por cada fixture: de que `.bin` viene, con que demografia/modelo se
     genero, y el comando exacto para regenerarla.

4.2. Dejar la seccion "Resultados" de `validation.md` completa (no solo el
     procedimiento, tambien los valores/observaciones obtenidos).

**Criterio de aceptacion**: alguien que no participo en esta fase puede
regenerar ambas fixtures siguiendo unicamente el README, sin tener que
preguntar nada adicional.
