# tech-stack.md — aws_demo

> Inferido de `model-fvc-sad/` (formato AWS real) y `to-integrate/`
> (dependencias de la funcionalidad nueva), mas la decision explicita de
> runtime del interesado.

## Runtime y contenedor

- **Python 3.10**, sobre la imagen base
  `public.ecr.aws/lambda/python:3.10` (la misma que ya usa
  `model-fvc-sad/Dockerfile`; se actualiza el `3.7` del
  `lambda_step_template/Dockerfile` generico porque las dependencias
  cientificas de `to-integrate` — `mahotas`, `librosa`, `h5py` — no son
  viables en 3.7).
- Dependencias de sistema (via `yum`, heredadas del `Dockerfile` de
  `model-fvc-sad`): `libsndfile`, `gcc`, `gcc-c++` (necesarias para
  `librosa`/`soundfile` y para compilar extensiones nativas). Puede requerir
  librerias adicionales para `mahotas` (nuevo) — a validar al portar
  `breath_phase_app`/`experimental_features` (roadmap Fase 5).
- Variables de entorno de contenedor heredadas: `MPLCONFIGDIR=/tmp`,
  `NUMBA_CACHE_DIR=/tmp` (matplotlib/numba no tienen permiso de escritura
  fuera de `/tmp` en Lambda).

## Formato de despliegue (canonico, de `lambda_step_template`)

- `Dockerfile` — construye la imagen; no se modifica su intencion (copia
  codigo, instala requirements, fija el `CMD`), solo se actualiza la version
  base de Python y las libs de sistema segun lo anterior.
- `main.py` — entry point; debe exponer `handler(event, context)` (el
  `CMD` del Dockerfile canonico es `main.handler`, a diferencia de
  `model-fvc-sad` que usa `lambda_handler.handler`).
- `aux_functions.py` — funciones auxiliares directas del step.
- Modulos/paquetes adicionales — el template permite subir archivos y
  subcarpetas extra (p. ej. un `src/` con submodulos), que es como se
  acomoda toda la funcionalidad portada desde `to-integrate/src/` sin romper
  el formato canonico.
- `requirements.txt` — pins de dependencias Python.
- `.dockerignore` — excluye `__pycache__`, `.pytest_cache`, `tests`,
  `__init__.py`, `.gitignore` del build.
- `__init__.py` — solo para que el interprete reconozca el step como modulo;
  no se toca.

## Dependencias Python (union de `model-fvc-sad/requirements.txt` +
lo que requieren los modulos nuevos de `to-integrate`)

Ya en produccion (`model-fvc-sad`):

```
numpy>=1.24
scipy>=1.10
pandas>=1.5
matplotlib>=3.6
joblib>=1.2
EMD-signal
imbalanced-learn
soxr==0.3.7
librosa>=0.10
statsmodels>=0.14
scikit-learn>=1.3
```

Nuevas, requeridas por los modulos que solo existen en `to-integrate`:

- `mahotas` — usado por `experimental_features()` (familia `haralick`,
  metrica `harB_correlation_std`) en `breath_phase_app/breath_phase_report.py`.
  Unica dependencia nueva de peso (libreria de vision con extensiones
  nativas en C++); su instalacion limpia en el contenedor 3.10 es parte de
  la validacion del roadmap (Fase 5).
- `h5py` — opcional. Solo lo usa `breath_phase_app/main.py::load_recording()`
  para el formato de entrada `.h5`. El pipeline de AWS siempre recibe `.bin`
  (via `DecodeBin`/`read_bin_file`), asi que `aws_demo` no necesita esta
  rama de carga de archivo; se documenta pero probablemente no se declare en
  el `requirements.txt` final salvo que se decida soportar `.h5` como input
  alterno.

`boto3` no se declara explicitamente en `model-fvc-sad/requirements.txt`
(esta preinstalado en el runtime de AWS Lambda), pero es una dependencia de
facto del handler (`s3_client`, `dynamodb`, `sns_client`).

## Modelo

- **Artefacto**: `best_model_FVC_only.pkl` (el mismo ya desplegado en
  `model-fvc-sad/data/`), cargado con `joblib.load`.
- El dataframe de features se reindexa contra `model.feature_names_in_`
  antes de predecir (patron ya usado en `model-fvc-sad/lambda_handler.py`);
  se descarta la columna `FVC_mic0_raw_FastExhale_Mango_confidence_label`
  (no es una feature numerica del modelo).

## Integracion AWS (heredada de `model-fvc-sad/lambda_handler.py`, no de
`to-integrate` — `to-integrate` no tiene esta capa)

- **Entrada**: evento SNS. `event['Records'][0]['Sns']['Message']` es un
  JSON con `sample_name`, `results_bucket`, `execution_id`, `redirection`
  (opcional), `table_name`, `userId` (opcional).
- **S3**: descarga `public/measurements/{sample_name}.bin` a `/tmp`;
  opcionalmente sube una imagen de resultado a
  `public/inference/{sample_name}.png`.
- **DynamoDB**: lee demografia del paciente desde una tabla `Users-*`
  (`height`, `weight`, con defaults si falla); lee/escribe estado y
  resultados en la tabla de proceso (`table_name`, item `execution_id`).
- **SNS**: si `redirection` esta presente, reenvia el evento original al
  topico de orquestacion (paso siguiente del pipeline).
- **Codigos de resultado**: los mismos que ya usa `model-fvc-sad`
  (`'2005'` exito, `'5002'` fallo al reenviar, `'5010'` fallo de descarga,
  `'5011'` fallo de extraccion de features) — se mantienen para no romper la
  interfaz.

## Pendiente de definir en implementacion (no bloquea la constitution)

- Como se representan `breath_phase_report` y `experimental_features`
  dentro del item de DynamoDB / `response` sin romper lo que ya consume el
  resto de la interfaz (aditivo). Se resuelve en `roadmap.md`, Fase 7.
- Si se mantiene la generacion/subida de la imagen PNG de resultado a S3
  (existe en `model-fvc-sad`, no en `to-integrate`). Se resuelve en
  `roadmap.md`, Fase 8.
