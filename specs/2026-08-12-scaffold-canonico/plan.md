# plan.md — Fase 1: Scaffold canonico vacio

> Grupos de tareas, cada uno con su propio criterio de aceptacion. Ver
> `requirements.md` para el alcance y `validation.md` para el detalle de
> cada chequeo mencionado aqui.

## Grupo 1 — Archivos canonicos vacios

1.1. Crear `aws_demo/__init__.py` (vacio, solo docstring, copiado del
     patron de `lambda_step_template/__init__.py`).
1.2. Crear `aws_demo/aux_functions.py` (vacio, solo docstring, copiado del
     patron de `lambda_step_template/aux_functions.py`).
1.3. Crear `aws_demo/requirements.txt` (vacio, solo el comentario del
     patron de `lambda_step_template/requirements.txt`).
1.4. Crear `aws_demo/.dockerignore` (basado en el de
     `lambda_step_template/.dockerignore`, extendido con `.venv/` y
     `specs/`).

**Criterio de aceptacion**: los 4 archivos existen en la raiz de
`aws_demo/`, con el contenido acordado en `requirements.md`; ninguno tiene
logica de negocio ni dependencias.

## Grupo 2 — Handler stub y Dockerfile

2.1. Crear `aws_demo/main.py` con `handler(event, context)` que retorna
     `json.dumps({"status": "ok", "message": "aws_demo scaffold stub"})`,
     sin leer nada de `event` ni `context`.
2.2. Crear `aws_demo/Dockerfile` basado en
     `lambda_step_template/Dockerfile`, actualizando `FROM` a
     `public.ecr.aws/lambda/python:3.10`, agregando el `yum install` de
     libs nativas (`libsndfile gcc gcc-c++`) y las 2 `ENV`
     (`MPLCONFIGDIR`, `NUMBA_CACHE_DIR`), sin agregar ningun `COPY` de
     `src/` ni `data/`.

**Criterio de aceptacion**: `aws_demo/main.py` importa sin error y
`handler({}, None)` retorna el JSON acordado al correrlo localmente (fuera
de Docker, solo con Python); `aws_demo/Dockerfile` referencia unicamente
`main.py`/`aux_functions.py`/`requirements.txt` (nada de
`to-integrate`/`model-fvc-sad`).

## Grupo 3 — Build y verificacion local del contenedor

3.1. Build de la imagen Docker desde `aws_demo/`
     (`docker build -t aws-demo-scaffold aws_demo/`).
3.2. Levantar el contenedor localmente (Runtime Interface Emulator que ya
     trae la imagen base `public.ecr.aws/lambda/python`) e invocar el
     handler con un evento vacio y con uno no vacio.
3.3. Confirmar que ambas respuestas son exactamente el JSON fijo acordado.

**Criterio de aceptacion**: `docker build` termina sin error; ambas
invocaciones locales devuelven `{"status": "ok", "message": "aws_demo
scaffold stub"}` (serializado), sin excepciones en los logs del
contenedor.

## Grupo 4 — Documentar

4.1. Registrar en `validation.md`, seccion "Resultados", los comandos
     exactos usados y su salida real (no solo "paso"/"verde").
4.2. Si algo se desvio de `requirements.md` durante la ejecucion,
     documentarlo ahi explicitamente — nunca en silencio.

**Criterio de aceptacion**: `validation.md` tiene su seccion "Resultados"
completa, con evidencia real de los 3 niveles.
