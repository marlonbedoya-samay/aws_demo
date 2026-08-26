"""Reimplementa el flujo de `to-integrate/main.py` como funcion reusable.

Reproduce, en el mismo orden, los pasos 1-5 de `to-integrate/main.py`
(decodificar el .bin -> features FVC -> inferencia SAD -> respiratory
movement / breath phase / experimental features -> ensamblar
`global_json_response`), sin importar ese archivo (tiene paths absolutos de
otra maquina). El paso 6 (visualizacion) vive aparte, en `plot_fixture.py`.

Unica desviacion deliberada respecto a `to-integrate/main.py`: el manejo del
feature dataframe antes de predecir sigue el patron de
`model-fvc-sad/lambda_handler.py` (drop de 1 columna + `reindex` contra
`model.feature_names_in_`), no el drop de 2 columnas de `main.py` (escrito
para un modelo distinto). Ver
`aws_demo/specs/2026-08-11-fixture-referencia/requirements.md`, seccion
"Desviacion deliberada", para la evidencia y la aprobacion.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import joblib

REPO_ROOT = Path(__file__).resolve().parents[3]
TO_INTEGRATE_DIR = REPO_ROOT / "to-integrate"
FIXTURES_DIR = Path(__file__).resolve().parent
BINS_DIR = FIXTURES_DIR / "data"
DEFAULT_MODEL_PATH = REPO_ROOT / "model-fvc-sad" / "data" / "best_model_FVC_only.pkl"

if str(TO_INTEGRATE_DIR) not in sys.path:
    sys.path.insert(0, str(TO_INTEGRATE_DIR))

from src.read_bin_file import read_bin_file
from src.detrend_acoustic_bands import detrend_acoustic_bands
from src.extract_fvc_features import extract_fvc_features
from src.breath_phase_app.breath_phase_report import breath_phase_report, experimental_features
from src.fvc_auto_segmenter_module.src.acc_perpendicular_projection import acc_perpendicular_projection
from src.fvc_auto_segmenter_module.src.get_fvc_segment_from_acc import get_fvc_segment_from_acc


def generate_global_json_response(bin_path, model, demo_height_cm=187, demo_weight_kg=84):
    """Corre el pipeline completo sobre un .bin y devuelve `global_json_response`.

    Mismos pasos que `to-integrate/main.py` (L21-84), en el mismo orden.
    """
    # ---- 1. READ MANEUVER BIN ----
    t, internal_mic, external_mic, acc, temp, fs = read_bin_file(str(bin_path))
    internal_mic_detrended = detrend_acoustic_bands(internal_mic)

    # ---- 2. FEATURE EXTRACTION ----
    features = extract_fvc_features(internal_mic_detrended, acc, fs)

    patient_demo = {
        "demo_height_cm": demo_height_cm,
        "demo_weight_kg": demo_weight_kg,
    }

    # ---- 3. SAD MODEL INFERENCE ----
    # Desviacion deliberada de main.py (ver docstring del modulo): drop de 1
    # columna + reindex contra feature_names_in_, patron de
    # model-fvc-sad/lambda_handler.py, no el drop de 2 columnas de main.py.
    features_complete = {**patient_demo, **features}
    X = pd.DataFrame([features_complete])
    X = X.drop(columns=["FVC_mic0_raw_FastExhale_Mango_confidence_label"], errors="ignore")
    X = X.reindex(columns=model.feature_names_in_)

    prediction = model.predict(X).flatten()
    probabilities = model.predict_proba(X).flatten()

    # ---- 4. ADDITIONAL FEATURES FOR CLINICAL REPORT ----
    if fs < 10:
        high_cutoff = 2.4
    else:
        high_cutoff = 3.0

    z_perpendicular = acc_perpendicular_projection(acc, fs, high_cutoff=high_cutoff)
    p1, p2, projected_acc, quality = get_fvc_segment_from_acc(
        acc, fs=fs, expand_secs=None, high_cutoff=high_cutoff, plot=False
    )

    breath_phase_analysis = breath_phase_report(acc[1:, :], internal_mic_detrended, fs)
    experimental_features_results = experimental_features(acc[1:, :], internal_mic_detrended, fs)

    # ---- 5. GLOBAL JSON RESPONSE ----
    global_json_response = {
        "status": "",
        "response": {
            "fs_hz": fs,
            "model_prediction": {
                "prediction": prediction,
                "probabilities": probabilities,
            },
            "respiratory_movement": z_perpendicular,
            "exhalation_segment_seconds": [p1 / fs, p2 / fs],
            "breath_phase_report": breath_phase_analysis,
            "experimental_features": experimental_features_results,
        },
    }

    raw_signals = {
        "t": t,
        "internal_mic": internal_mic,
        "external_mic": external_mic,
        "acc": acc,
        "temp": temp,
        "fs": fs,
    }

    return global_json_response, raw_signals


def _json_default(obj):
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


BIN_FILES = [
    BINS_DIR / "rl_meas_dsp_20260317_154559_3f87.bin",
    BINS_DIR / "rl_meas_dsp_20260317_164248_3f87.bin",
]

EXPECTED_RESPONSE_KEYS = {
    "fs_hz",
    "model_prediction",
    "respiratory_movement",
    "exhalation_segment_seconds",
    "breath_phase_report",
    "experimental_features",
}


if __name__ == "__main__":
    import json

    model = joblib.load(DEFAULT_MODEL_PATH)

    for bin_path in BIN_FILES:
        print(f"=== {bin_path.name} ===")
        global_json_response, _raw = generate_global_json_response(bin_path, model)
        response_keys = set(global_json_response["response"].keys())
        missing = EXPECTED_RESPONSE_KEYS - response_keys
        extra = response_keys - EXPECTED_RESPONSE_KEYS
        print(f"  corrio sin excepciones: True")
        print(f"  claves bajo response: {sorted(response_keys)}")
        print(f"  faltan claves esperadas: {sorted(missing) if missing else 'ninguna'}")
        print(f"  claves extra no esperadas: {sorted(extra) if extra else 'ninguna'}")

        out_path = FIXTURES_DIR / f"{bin_path.stem}.json"
        with open(out_path, "w") as fh:
            json.dump(global_json_response, fh, default=_json_default, indent=2)
        print(f"  fixture escrita en: {out_path}")
        print()
