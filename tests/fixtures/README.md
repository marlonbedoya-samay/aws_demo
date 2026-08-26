# Fixtures de referencia — Fase 0

Estas 2 fixtures son el "punto cero" de `to-integrate` (ver
`aws_demo/specs/mission.md` y
`aws_demo/specs/2026-08-11-fixture-referencia/`): el `global_json_response`
que produce el pipeline hoy, congelado como JSON, para comparar contra el
las Fases 2-9 mientras se porta a `aws_demo`.

## Que hay en esta carpeta

- `generate_fixture.py` — funcion reusable que reimplementa el flujo de
  `to-integrate/main.py` (decode -> features FVC -> modelo SAD ->
  respiratory movement / breath phase / experimental features -> ensamblar
  `global_json_response`). No importa `main.py` directamente (tiene paths
  absolutos de otra maquina).
- `plot_fixture.py` — las 5 graficas de revision visual (Nivel 3 de
  `validation.md`), en un archivo separado del generador.
- `data/` — los 2 `.bin` de entrada (copiados de
  `model-fvc-sad/src/fvc_auto_segmenter_module/data/FVC_bin_testing/`,
  verificados byte-identicos por `md5`). Ver "Origen fisico de los .bin" en
  `requirements.md` para el detalle.
- `rl_meas_dsp_20260317_154559_3f87.json`,
  `rl_meas_dsp_20260317_164248_3f87.json` — las 2 fixtures congeladas.
- `plots/*.png` — las graficas de Nivel 3 generadas para revision manual.

## Fixture 1 — `rl_meas_dsp_20260317_154559_3f87`

- **Bin de entrada**: `data/rl_meas_dsp_20260317_154559_3f87.bin` (32.9s,
  `fs=10`). Sustituyo al candidato inicial (`rl_meas_dsp_20260317_151526_3f87.bin`),
  que no paso el quality check `is_optimal` — ver "Sustitucion registrada"
  en `requirements.md`. Quality check de este bin: `is_optimal=True`,
  `confidence_label="Good"`.
- **Demografia**: hardcodeada, `demo_height_cm=187`, `demo_weight_kg=84`
  (igual que `to-integrate/main.py`).
- **Modelo**: `model-fvc-sad/data/best_model_FVC_only.pkl` (el modelo
  oficial, no `rf_best_model_FVC_only.pkl` que usa `to-integrate/main.py`
  de ejemplo).
- **experimental_features**: `n_valid_cycles=5` — `ffrac_hi`, `plv` y
  `harB_correlation_std` con valor real (no cae en el path de `error`).

## Fixture 2 — `rl_meas_dsp_20260317_164248_3f87`

- **Bin de entrada**: `data/rl_meas_dsp_20260317_164248_3f87.bin` (37.2s,
  `fs=10`). Sustituyo al candidato inicial (`rl_meas_dsp_20260317_170355_3f87_1.bin`),
  que no paso `is_optimal` — ver "Sustitucion registrada" en
  `requirements.md`. Quality check de este bin: `is_optimal=True`,
  `confidence_label="Excellent"`. Emite el aviso de consola "Pocos picos
  detectados, usando maximos globales" durante la deteccion de picos — no
  es un error.
- **Demografia**: igual que Fixture 1 (187cm/84kg).
- **Modelo**: igual que Fixture 1 (`best_model_FVC_only.pkl`).
- **experimental_features**: `n_valid_cycles=0` — cae en el path de
  `error` documentado (`"fewer than 3 valid cycles (0) — no feature
  computed"`), comportamiento esperado, no un bug.

## Desviaciones deliberadas respecto a `to-integrate/main.py`

Ver `aws_demo/specs/2026-08-11-fixture-referencia/requirements.md` para el
detalle y la evidencia completa. Resumen:

1. **Feature dataframe antes de predecir**: se usa el patron de
   `model-fvc-sad/lambda_handler.py` (drop de 1 columna +
   `X.reindex(columns=model.feature_names_in_)`), no el drop de 2 columnas
   sin `reindex` de `main.py` — ese script fue escrito para
   `rf_best_model_FVC_only.pkl`, un modelo distinto al oficial.
2. **Corte de 25s en `breath_phase_report`/`experimental_features`**
   (`to-integrate/main.py` L65-66): esta fixture **no** lo adopta — sigue
   usando la señal completa. Ver "Bloqueo de datos" en `requirements.md`.

## Como regenerar ambas fixtures

### 1. Entorno (una sola vez)

Requiere Python 3.10. Si no tienes `uv` instalado: `curl -LsSf
https://astral.sh/uv/install.sh | sh` (o ver https://docs.astral.sh/uv/).

```bash
cd DEMO_REFACTOR   # raiz del repo
uv venv --python 3.10 aws_demo/.venv
source aws_demo/.venv/bin/activate
uv pip install \
  "numpy>=1.24" "scipy>=1.10" "pandas>=1.5" "matplotlib>=3.6" "joblib>=1.2" \
  "EMD-signal" "imbalanced-learn" "soxr==0.3.7" "librosa>=0.10" "statsmodels>=0.14" \
  "scikit-learn>=1.3" "mahotas"
```

### 2. Generar las fixtures

Desde la raiz del repo, con el venv activado:

```bash
export MPLCONFIGDIR=/tmp
export NUMBA_CACHE_DIR=/tmp
python aws_demo/tests/fixtures/generate_fixture.py
```

Esto sobreescribe `rl_meas_dsp_20260317_154559_3f87.json` y
`rl_meas_dsp_20260317_164248_3f87.json` en esta carpeta. Si el pipeline no
cambio, el resultado es identico al ya congelado (determinismo verificado,
ver `validation.md` Nivel 2) — si cambio legitimamente (correccion real del
pipeline en una fase futura), la fixture se regenera asi y se vuelve a
pasar por los 3 niveles de `validation.md`. Nunca se edita el JSON a mano.

### 3. Regenerar las graficas de revision visual (opcional)

```bash
python - <<'EOF'
import sys
sys.path.insert(0, "aws_demo/tests/fixtures")
from generate_fixture import generate_global_json_response, BIN_FILES
from plot_fixture import plot_fixture_results
import joblib

model = joblib.load("model-fvc-sad/data/best_model_FVC_only.pkl")
for bp in BIN_FILES:
    gjr, raw = generate_global_json_response(bp, model)
    fig = plot_fixture_results(gjr, raw, title=bp.name)
    fig.savefig(f"aws_demo/tests/fixtures/plots/{bp.stem}.png", dpi=110)
EOF
```
