# validation.md — Fase 1: Scaffold canonico vacio

> Como verificar que el scaffold de `aws_demo` construye como imagen
> Docker y que el handler stub responde correctamente, antes de empezar a
> portar logica real en la Fase 2. Los 3 niveles son obligatorios; ninguno
> sustituye a los otros.

## Nivel 1 — Estructura de archivos

- `aws_demo/` contiene exactamente estos archivos canonicos en su raiz:
  `Dockerfile`, `main.py`, `aux_functions.py`, `requirements.txt`,
  `.dockerignore`, `__init__.py` (mas `specs/`, `tests/`, `.venv/` — no
  forman parte del scaffold canonico, son artefactos de la Fase 0 y de
  este proceso de spec, y estan excluidos del build context via
  `.dockerignore`).
- Comparacion manual contra `lambda_step_template/`: mismos nombres de
  archivo, mismo proposito por archivo (ver `requirements.md`, tabla de
  "Decisiones tomadas", para las diferencias intencionales: base de
  imagen, libs nativas, `CMD`).
- `aux_functions.py` y `requirements.txt` no tienen contenido mas alla del
  docstring/comentario heredado del template — cero logica, cero
  dependencias.

## Nivel 2 — Build de la imagen

- Comando: `docker build -t aws-demo-scaffold aws_demo/` (contexto =
  `aws_demo/`, el `.dockerignore` evita arrastrar `specs/` ni `.venv/` al
  daemon de Docker).
- Debe terminar con exit code `0`, sin errores de "file not found" para
  `main.py`/`aux_functions.py`/`requirements.txt`.
- Verificar que el modulo importa sin error dentro de la imagen ya
  construida:
  `docker run --rm --entrypoint python aws-demo-scaffold -c "import main; print('ok')"`.

## Nivel 3 — Invocacion local del handler

- Levantar el contenedor:
  `docker run --rm -p 9000:8080 aws-demo-scaffold` (usa el Runtime
  Interface Emulator que ya trae la imagen base
  `public.ecr.aws/lambda/python`).
- Invocar con evento vacio:
  `curl -s -XPOST "http://localhost:9000/2015-03-31/functions/function/invocations" -d '{}'`.
- Invocar con evento no vacio:
  `curl -s -XPOST "http://localhost:9000/2015-03-31/functions/function/invocations" -d '{"foo": "bar"}'`.
- Ambas respuestas deben ser identicas y exactamente el JSON fijo
  acordado (serializado por `json.dumps`, tal como lo retorna el handler):
  `"{\"status\": \"ok\", \"message\": \"aws_demo scaffold stub\"}"`. El
  stub debe ignorar el `event` por completo — no tiene logica de negocio.

## Como se usa este scaffold en fases posteriores

- Desde la Fase 2 en adelante se agregan modulos/paquetes dentro de
  `aws_demo/` (p. ej. `src/`) y se actualiza `requirements.txt`
  incrementalmente, sin romper el formato canonico verificado aqui.
- Si una fase futura necesita cambiar el `Dockerfile` mas alla de agregar
  `COPY`/`RUN` (p. ej. cambiar la base de imagen), se documenta como
  decision explicita en el `requirements.md` de esa fase, nunca en
  silencio.

## Resultados (2026-08-12)

- **Nivel 1 (estructura de archivos): EN VERDE.** `aws_demo/` tiene los 6
  archivos canonicos (`Dockerfile`, `main.py`, `aux_functions.py`,
  `requirements.txt`, `.dockerignore`, `__init__.py`) en su raiz.
  `aux_functions.py` y `requirements.txt` sin logica/dependencias reales.
  Unica desviacion respecto al plan original: `requirements.txt` usa
  comentarios `#` en vez del docstring literal del template — ver
  `requirements.md`, "Desviacion registrada", el docstring rompe `pip
  install`.
- **Nivel 2 (build de la imagen): EN VERDE.**
  - `docker build -t aws-demo-scaffold aws_demo/` — exit code `0`, sin
    errores. `yum install -y libsndfile gcc gcc-c++` y
    `pip3 install -r requirements.txt --target "${LAMBDA_TASK_ROOT}"`
    corrieron sin fallos (0.4s, requirements.txt vacio).
  - `docker run --rm --entrypoint python3 aws-demo-scaffold -c "import main; print('ok')"`
    → `ok`, sin excepciones.
- **Nivel 3 (invocacion local del handler): EN VERDE.**
  - Contenedor levantado: `docker run --rm -d -p 9000:8080 aws-demo-scaffold`.
  - Evento vacio (`-d '{}'`) →
    `"{\"status\": \"ok\", \"message\": \"aws_demo scaffold stub\"}"`.
  - Evento no vacio (`-d '{"foo": "bar"}'`) → identico al anterior — el
    stub ignora el `event` como se esperaba.
  - Logs del contenedor: ambas invocaciones con `status: success`, `0`
    excepciones, `INIT RTDONE(status: success)`.

**Conclusion**: los 3 niveles en verde. El scaffold canonico de la Fase 1
queda listo para que la Fase 2 empiece a portar codigo real de
`to-integrate/src/`.
