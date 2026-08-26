# requirements.md — Fase 1: Scaffold canonico vacio

> Fase 1 del roadmap de `aws_demo` (ver `../roadmap.md`). Se apoya en
> `../mission.md` (formato canonico de `lambda_step_template`) y
> `../tech-stack.md` (runtime 3.10, libs nativas, `CMD main.handler`).
> Sigue a la Fase 0 (fixture de referencia, cerrada con salvedad).

## Contexto

Antes de portar logica real (Fases 2-6), `aws_demo` necesita existir en el
formato canonico exacto de `lambda_step_template` — mismos archivos, mismo
layout — para que portar codigo despues sea encajar piezas en una
estructura ya valida, no inventar la estructura sobre la marcha. La Fase 1
no mueve ninguna logica de `to-integrate`; es intencionalmente vacia salvo
un handler stub.

## Alcance

- Crear, directamente en la raiz de `aws_demo/` (mismo nivel que `specs/`
  y `tests/`), los archivos canonicos de `lambda_step_template`:
  `Dockerfile`, `main.py`, `aux_functions.py`, `requirements.txt`,
  `.dockerignore`, `__init__.py`.
- **Dockerfile**: se parte del de `lambda_step_template`, actualizando
  solo lo que `tech-stack.md` ya decidio:
  - `FROM public.ecr.aws/lambda/python:3.10` (no el `3.7` del template
    generico).
  - `RUN yum install -y libsndfile gcc gcc-c++ && yum clean all`
    (heredado de `model-fvc-sad/Dockerfile` — libs nativas para
    `librosa`/`soundfile` y para compilar extensiones; necesarias mas
    adelante, no en esta fase, pero se agregan ya para no reabrir el
    Dockerfile en cada fase).
  - `ENV MPLCONFIGDIR=/tmp` y `ENV NUMBA_CACHE_DIR=/tmp`.
  - `COPY main.py`, `COPY aux_functions.py`, `COPY requirements.txt` —
    igual que el template. **Sin** `COPY src/` ni `COPY data/` (eso es
    Fase 2 en adelante).
  - `CMD ["main.handler"]` (no `lambda_handler.handler` como
    `model-fvc-sad` — asi lo fija `tech-stack.md`).
- **`main.py`**: expone `handler(event, context)` que retorna un JSON fijo,
  sin logica de negocio, sin leer `event` ni `context`. Contenido acordado
  con el usuario (2026-08-12):
  ```json
  {"status": "ok", "message": "aws_demo scaffold stub"}
  ```
- **`aux_functions.py`**: vacio — solo el docstring del template, sin
  funciones todavia.
- **`requirements.txt`**: vacio — solo el comentario del template, cero
  dependencias, porque no hay logica de negocio que las use todavia. Las
  dependencias cientificas de `tech-stack.md` (`numpy`, `scipy`, `mahotas`,
  etc.) se agregan incrementalmente en las Fases 2-6, cuando el codigo que
  las usa se porte — no todas de una vez aqui.
- **`.dockerignore`**: basado en el de `lambda_step_template` (excluye
  `__pycache__`, `.pytest_cache`, `tests`, `__init__.py`, `.gitignore`),
  extendido con `.venv/` y `specs/` — carpetas propias de `aws_demo` que no
  existen en el template generico y que no deben entrar al build context
  del contenedor (`specs/` es documentacion; `.venv/` es el entorno local
  usado para generar la fixture de la Fase 0, no algo que corra dentro del
  contenedor).
- **`__init__.py`**: vacio — solo el docstring del template.

## Fuera de alcance de esta fase

- No se porta ningun modulo de `to-integrate/src/` — eso empieza en la
  Fase 2.
- No hay logica de negocio en el handler — el JSON que retorna es fijo, no
  depende del `event` ni de ningun calculo.
- No se agregan dependencias Python mas alla del `requirements.txt` vacio.
- No se conecta a S3/DynamoDB/SNS — eso empieza en la Fase 7.
- No se toca `to-integrate/` ni `model-fvc-sad/` — solo lectura, igual que
  en todas las fases (ver `mission.md`, sin excepciones vigentes).
- No se modifica `lambda_step_template/` — es la referencia de formato, se
  lee, no se edita.

## Entregables

- `aws_demo/Dockerfile`, `aws_demo/main.py`, `aws_demo/aux_functions.py`,
  `aws_demo/requirements.txt`, `aws_demo/.dockerignore`,
  `aws_demo/__init__.py`.
- Evidencia de que la imagen construye (`docker build`) y el handler stub
  responde (invocacion local) — ver `validation.md`.

## Decisiones tomadas (registro)

| Decision | Eleccion | Quien / cuando |
|---|---|---|
| Ubicacion de los archivos canonicos | Raiz de `aws_demo/` (mismo nivel que `specs/`, `tests/`) | Ya implicito en `roadmap.md` ("crear `aws_demo/` con la estructura exacta de `lambda_step_template`") |
| Nombre y base de la rama de trabajo | `aws_demo/fase1-scaffold-canonico`, desde `dev` | Usuario, 2026-08-12 |
| Contenido del JSON fijo del handler stub | `{"status": "ok", "message": "aws_demo scaffold stub"}` | Usuario, 2026-08-12 |
| Base de la imagen Docker | `public.ecr.aws/lambda/python:3.10` | Ya fijado en `tech-stack.md` |
| Libs nativas del Dockerfile | `libsndfile`, `gcc`, `gcc-c++` (via `yum`) | Ya fijado en `tech-stack.md`, heredado de `model-fvc-sad/Dockerfile` |
| CMD del Dockerfile | `main.handler` | Ya fijado en `tech-stack.md` (a diferencia de `model-fvc-sad`, que usa `lambda_handler.handler`) |
| `requirements.txt` en esta fase | Vacio (sin pins) | Ya fijado en `roadmap.md` Fase 1 ("`requirements.txt` vacio") |
| `.dockerignore` | Extiende el del template con `.venv/` y `specs/` | Inferido — carpetas propias de `aws_demo` ausentes en el template generico |

## Pendientes / decisiones abiertas

- Ninguna conocida al cierre de este documento. Si aparece alguna durante
  la ejecucion del plan, se registra aqui — nunca en silencio.

## Desviacion registrada — contenido de `requirements.txt` (Grupo 1, Tarea 1.3)

El `requirements.txt` de `lambda_step_template` usa como placeholder un
docstring de Python (`"""..."""`) dentro de un archivo `.txt`. Al probarlo
con `pip install -r requirements.txt` (necesario en el Grupo 3, dentro del
`Dockerfile`), pip intenta parsear cada linea como un requirement y falla:
`Invalid requirement: '"""'`. Esto rompe el build de la imagen.

**Correccion aplicada**: el `requirements.txt` de `aws_demo` usa
comentarios `#` (que pip si ignora) en vez del docstring literal del
template. Contenido semanticamente equivalente (mismo texto de ejemplo),
solo cambia el estilo de comentario. Verificado explicitamente
(2026-08-12): `pip install -r aws_demo/requirements.txt` instala sin error
con el archivo corregido, y falla con el contenido original del template.
No afecta ninguna decision de alcance — sigue vacio de dependencias
reales.
