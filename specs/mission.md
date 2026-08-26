# mission.md — aws_demo

> Fundado por ingenieria inversa (Modo E) sobre `to-integrate/`, `model-fvc-sad/`
> y `lambda_step_template/`, mas las decisiones explicitas del interesado
> registradas en "Decisiones" abajo. Fuente primaria: `README.md` del repo.

## Que es aws_demo

Una tercera carpeta que porta **toda la funcionalidad del pipeline de
`to-integrate`** al **formato canonico de despliegue AWS** definido por
`lambda_step_template`, usando `model-fvc-sad` como referencia de "que se ve
un step ya corriendo en AWS".

En una frase: la logica vive en `to-integrate` (fuente de verdad), el formato
vive en `lambda_step_template` (canonico) y en `model-fvc-sad` (referencia de
integracion AWS real: eventos, DB, contenedor). `aws_demo` es el punto donde
ambos se encuentran.

## Los tres subproyectos de referencia

- **to-integrate** — fuente de verdad de la funcionalidad. Pipeline completo:
  decodificacion del `.bin`, extraccion de features FVC, inferencia del
  modelo SAD, **mas** los modulos nuevos que no existen todavia en
  produccion: `breath_phase_app` (mapa de fase respiratoria, tasa de
  respiracion) y sus `experimental_features` (ffrac_hi, plv,
  harB_correlation_std). No esta formateado para AWS.
- **model-fvc-sad** — el mismo pipeline (sin los modulos nuevos) ya
  corriendo en el formato de interfaz AWS: lee eventos SNS, se conecta a
  DynamoDB y S3, publica a un SNS de orquestacion, y se despliega en
  contenedor. El formato es funcional pero no canonico (nombres de archivo,
  organizacion de modulos).
- **lambda_step_template** — el formato canonico que debe seguir todo step:
  `Dockerfile`, `main.py` (entry point, funcion `handler(event, context)`),
  `aux_functions.py`, `requirements.txt`, `.dockerignore`, `__init__.py`. El
  template permite agregar archivos/paquetes adicionales dentro del step sin
  romper el formato, lo cual es lo que permite acomodar toda la funcionalidad
  extra de `to-integrate`.

## Decisiones de alcance para v1

- **Alcance completo desde v1**: `aws_demo` debe exponer, desde su primera
  version funcional, el pipeline **completo** de `to-integrate` — no solo lo
  que ya esta en produccion via `model-fvc-sad`. Esto incluye
  `breath_phase_report()` y `experimental_features()` (con su dependencia
  nueva, `mahotas`), ademas de la extraccion de features FVC y la inferencia
  SAD. Ver `roadmap.md` para como esto se divide en fases pequenas — "v1
  completa" no significa "un solo paso".
- **Modelo oficial**: `best_model_FVC_only.pkl` (el mismo que ya usa
  `model-fvc-sad/lambda_handler.py` en produccion), no
  `rf_best_model_FVC_only.pkl` (el que usa el script de ejemplo de
  `to-integrate`). Portar el pipeline no implica cambiar el modelo desplegado.

## Notas de los interesados (README)

- "Quiero la funcionalidad de `to-integrate`, no la de `model-fvc-sad`,
  porque `to-integrate` tiene las funciones nuevas del pipeline."
- "El formato de AWS de `model-fvc-sad` es correcto pero no canonico; el
  formato canonico es el de `lambda_step_template`."
- "`aws_demo` debe leer eventos y conectarse a las bases de datos igual que
  los otros steps de AWS."
- "El resultado debe poder desplegarse como los demas steps (contenedor,
  handler, dependencias)."

## Lo que NO queremos (por ahora)

- No reescribir la logica de extraccion de features ni del modelo: se porta
  tal cual desde `to-integrate`, no se reinventa.
- No modificar `model-fvc-sad` ni `to-integrate`: son fuentes de referencia,
  `aws_demo` es un destino nuevo. Sin excepciones vigentes — los 2 `.bin`
  de la fixture de referencia (Fase 0) viven en
  `aws_demo/tests/fixtures/data/`, nunca dentro de `to-integrate/` ni de
  `model-fvc-sad/`. (Una version anterior de este documento registro una
  excepcion puntual para copiar esos `.bin` dentro de `to-integrate/data/`;
  se corrigio al reestructurar el repo — los datos de la fixture se
  relocalizaron a `aws_demo/`, por lo que la regla vuelve a cumplirse sin
  matices. Detalle en
  `specs/2026-08-11-fixture-referencia/requirements.md`.)
- No cambiar el formato de salida que ya consume el resto de la interfaz de
  AWS — los campos que ya existen en la tabla `ProcessExecution`
  (`fvc_prediction`, `fvc_probabilities`, `fvc_classes`, `status`, `response`)
  se mantienen. Los datos nuevos de `to-integrate` (breath_phase_report,
  experimental_features) se agregan de forma **aditiva**, nunca reemplazando
  o renombrando algo que ya exista. La forma exacta de esa adicion es una
  decision de implementacion que se resuelve en la fase del roadmap donde se
  ensambla el handler AWS (ver `roadmap.md`, Fase 7).

## Como sabremos que quedo bien

- `aws_demo` produce los mismos resultados que `to-integrate` sobre los
  mismos datos de entrada (paridad de funcionalidad), incluyendo prediccion,
  probabilidades, features derivadas, breath_phase_report y
  experimental_features.
- `aws_demo` corre en el formato de AWS: lee eventos, se conecta a las bases
  de datos, y se despliega como los demas steps.
- La estructura de `aws_demo` sigue el formato canonico de
  `lambda_step_template`.
  - **Deferido temporalmente (2026-08-12)**: por decision del usuario de
    priorizar "entrega inmediata", las Fases 2-9 del roadmap se colapsaron
    en una integracion directa sobre la base de `model-fvc-sad`
    (`lambda_handler.py`/`lambda_handler.handler`), no sobre el scaffold
    canonico que ya se habia construido en la Fase 1
    (`main.py`/`main.handler`). Este criterio de exito **no se cumple
    todavia** — queda registrado como pendiente explicito en
    `roadmap.md`, Fase 10 ("Limpieza a formato canonico"), no como drift
    silencioso.

## Idea de futuro

Que `aws_demo` sirva de plantilla para portar otros pipelines de
`to-integrate` al formato AWS — la primera vez que se hace este tipo de
migracion, documentada lo suficiente para repetirse.
