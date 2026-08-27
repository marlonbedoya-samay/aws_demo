"""Prueba local de la integracion directa (to-integrate injertado en
model-fvc-sad), sin mocks de AWS.

No invoca handler(event, context) (eso requiere S3/DynamoDB/SNS). En vez de
eso, importa lambda_handler.py como modulo y llama directamente a las mismas
funciones/objetos que el handler usa (extract_fvc_features, model,
breath_phase_report, experimental_features, etc.), replicando exactamente la
misma secuencia que hay dentro de handler() para un .bin local. Valida que
el resultado tiene las secciones nuevas ademas de las que ya tenia.

Uso:
    # Todos los .bin de aws_demo/tests/local_bins/ (default)
    python aws_demo/tests/local_integration_check.py

    # Una carpeta o archivos especificos
    python aws_demo/tests/local_integration_check.py ruta/a/carpeta
    python aws_demo/tests/local_integration_check.py bin1.bin bin2.bin

Cada .bin produce un JSON en aws_demo/tests/local_integration_output/,
mismo nombre base que el .bin. Un bin que falle no detiene a los demas.
"""
import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AWS_DEMO_DIR = REPO_ROOT / "aws_demo"
DEFAULT_BINS_DIR = AWS_DEMO_DIR / "tests" / "local_bins"
DEFAULT_OUTPUT_DIR = AWS_DEMO_DIR / "tests" / "local_integration_output"

os.environ.setdefault("MODEL_PATH", str(AWS_DEMO_DIR / "data" / "best_model_FVC_only.pkl"))

if str(AWS_DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(AWS_DEMO_DIR))

import pandas as pd  # noqa: E402
import lambda_handler as lh  # noqa: E402

EXISTING_FIELDS = {"fvc_prediction", "fvc_probabilities", "fvc_classes"}
NEW_FIELDS = {"respiratory_movement", "exhalation_segment_seconds", "breath_phase_report", "experimental_features"}
QUALITY_FIELD = {"quality"}


def resolve_bin_paths(args):
    if not args:
        paths = sorted(DEFAULT_BINS_DIR.glob("*.bin"))
    else:
        paths = []
        for a in args:
            p = Path(a)
            if p.is_dir():
                paths.extend(sorted(p.glob("*.bin")))
            else:
                paths.append(p)
    return paths


def run(bin_path):
    t, internal_mic, external_mic, acc, temp, fs = lh.load_decode_bin(str(bin_path))
    acc = acc / 16384
    internal_mic = lh.detrend_acoustic_bands(internal_mic)

    features = lh.extract_fvc_features(internal_mic, acc, fs)

    height_cm, weight_kg = 187.0, 84.0
    patient_demo = {"demo_height_cm": height_cm, "demo_weight_kg": weight_kg}
    X = pd.DataFrame([{**patient_demo, **features}])
    X = X.drop(columns=["FVC_mic0_raw_FastExhale_Mango_confidence_label"], errors="ignore")
    X = X.reindex(columns=lh.model.feature_names_in_)

    prediction = int(lh.model.predict(X)[0])
    probabilities = lh.model.predict_proba(X)[0].tolist()

    n_cut = int(30 * fs)  # nsamples global para corte de resting y fvc segments

    high_cutoff = 2.4 if fs < 10 else 3.0
    z_perpendicular = lh.acc_perpendicular_projection(acc, fs, low_cutoff=0.08, high_cutoff=high_cutoff)
    z_resting_segment = z_perpendicular[:n_cut]

    resting_quality = lh.review_resting_quality_light(z_resting_segment, fs)
    resting_quality = lh.add_quality_description_resting(resting_quality)
    print(resting_quality)

    p1, p2, _, quality_info = lh.get_fvc_segment_from_acc(acc, fs=fs, expand_secs=None, high_cutoff=high_cutoff, search_start_sec=n_cut // fs, plot=False)
    is_optimal, stats, _min_entropy_axis = quality_info
    fvc_score = round(stats["confidence_percentage"] / 100, 2)
    fvc_assessment = lh._quality_assessment(fvc_score)
    fvc_details = lh.QUALITY_ASSESSMENT_DETAILS[fvc_assessment]

    combined_score = round(min(resting_quality["score"], fvc_score), 2)
    combined_assessment, combined_details = lh._combine_quality(
        resting_quality["level"], resting_quality["description"], fvc_assessment, fvc_details
    )
    quality = {
        "score": combined_score,
        "assessment": combined_assessment,
        "details": combined_details,
        "is_optimal": bool(is_optimal),
    }
    # Corte a 30s (to-integrate/main.py L65-66, unificado con la ventana de
    # busqueda del autosegmentador -- ver search_start_sec en
    # get_fvc_segment_from_acc, Fase 17 Grupo 1) — mismo fix que
    # lambda_handler.py: acc se alinea con internal_mic primero (acc[1:]),
    # y el corte de 30s (n_cut) se aplica a ambos por igual, para que no
    # queden desfasados en 1 muestra.
    acc_aligned = acc[1:, :]
    breath_phase_result = lh.breath_phase_report(acc_aligned[:n_cut, :], internal_mic[:n_cut, :], fs)
    experimental_features_result = lh.experimental_features(acc_aligned[:n_cut, :], internal_mic[:n_cut, :], fs)

    fvc_result = {
        "fvc_prediction": prediction,
        "fvc_probabilities": probabilities,
        "fvc_classes": lh.model.classes_.tolist(),
        "respiratory_movement": z_perpendicular,
        "exhalation_segment_seconds": [p1 / fs, p2 / fs],
        "breath_phase_report": breath_phase_result,
        "experimental_features": experimental_features_result,
        "quality": quality,
    }
    return fvc_result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bins", nargs="*", help="carpeta(s) o archivo(s) .bin (default: aws_demo/tests/local_bins/)")
    args = parser.parse_args()

    bin_paths = resolve_bin_paths(args.bins)
    if not bin_paths:
        print(f"No se encontraron .bin en {DEFAULT_BINS_DIR} (ni se paso ninguna ruta). Nada que hacer.")
        sys.exit(0)

    DEFAULT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    summary = []
    for bin_path in bin_paths:
        print(f"\n=== {bin_path.name} ===")
        try:
            result = run(bin_path)
        except Exception as e:
            print(f"  FALLO: {e}")
            summary.append((bin_path.name, "ERROR", str(e)))
            continue

        keys = set(result.keys())
        missing_existing = EXISTING_FIELDS - keys
        missing_new = NEW_FIELDS - keys
        missing_quality = QUALITY_FIELD - keys

        print(f"  claves presentes: {sorted(keys)}")
        print(f"  campos existentes (fvc_prediction/probabilities/classes) presentes: {not missing_existing}")
        print(f"  campos nuevos (breath_phase_report/experimental_features/...) presentes: {not missing_new}")
        print(f"  campo quality (Fase 17) presente: {not missing_quality}  ->  {result.get('quality')}")

        out_path = DEFAULT_OUTPUT_DIR / f"{bin_path.stem}.json"
        with open(out_path, "w") as fh:
            json.dump(result, fh, default=lh._json_default, indent=2)
        print(f"  fixture escrita en: {out_path}")

        status = "OK" if not missing_existing and not missing_new and not missing_quality else "CAMPOS FALTANTES"
        summary.append((bin_path.name, status, result.get("fvc_prediction")))

    print("\n=== Resumen ===")
    for name, status, extra in summary:
        print(f"  {name}: {status}" + (f" (fvc_prediction={extra})" if status != "ERROR" else f" ({extra})"))
