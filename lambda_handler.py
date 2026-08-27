import matplotlib
matplotlib.use("Agg")

import json
import logging
import os

import boto3
from boto3.dynamodb.conditions import Attr, Key
import joblib
import numpy as np
import pandas as pd

from src.detrend_acoustic_bands import detrend_acoustic_bands
from src.load_decode_bin import load_decode_bin
from src.extract_fvc_features import extract_fvc_features
from src.fvc_auto_segmenter_module.src.get_fvc_segment_from_acc import get_fvc_segment_from_acc, FVCSegmentTooShortError
from src.fvc_auto_segmenter_module.src.review_measurement_quality import MangoConsensusNotFoundError
from src.fvc_auto_segmenter_module.src.acc_perpendicular_projection import acc_perpendicular_projection
from src.breath_phase_app.breath_phase_report import breath_phase_report, experimental_features
from src.quality.review_resting_quality_light import review_resting_quality_light, add_quality_description_resting

logging.getLogger().setLevel(logging.INFO)

s3_client  = boto3.client('s3')
dynamodb   = boto3.resource('dynamodb')
sns_client = boto3.client('sns')

MODEL_PATH = os.environ.get("MODEL_PATH", "data/best_model_FVC_only.pkl")
model = joblib.load(MODEL_PATH)

# ── Bloque `quality` del JSON de salida (Fase 17 Grupo 4) ───────────────────
# score = confidence_percentage del gate de acelerometro (review_measurement_quality,
# dentro de get_fvc_segment_from_acc) / 100 -- no el Mango_confidence_* acustico que
# ya alimenta al modelo como feature en extract_fvc_features.py.
QUALITY_SCORE_LOW_MAX = 0.40
QUALITY_SCORE_HIGH_MIN = 0.70
QUALITY_ASSESSMENT_DETAILS = {
    "high": "There are no detectable problems or artifacts in the measurement.",
    "medium": "The measurement is usable but shows moderate artifacts; interpret results with some caution.",
    "low": "The measurement shows significant artifacts and may be unreliable; consider repeating it.",
}


def _quality_assessment(score):
    if score < QUALITY_SCORE_LOW_MAX:
        return "low"
    if score < QUALITY_SCORE_HIGH_MIN:
        return "medium"
    return "high"


# resting y fvc clasifican high/medium/low con umbrales propios y distintos
# (resting: 0.6/0.8 en add_quality_description_resting; fvc: 0.40/0.70 arriba).
# El assessment combinado se deriva del nivel mas debil de los dos -- no de
# _quality_assessment(score_combinado) -- para que nunca quede un assessment
# "high" con un detail que describe un problema medium/low (banda 0.70-0.80
# donde los dos umbrales no coinciden).
QUALITY_LEVEL_RANK = {"low": 0, "medium": 1, "high": 2}
RESTING_LABEL = "normal_respiration"
FVC_LABEL = "forced_exhalation"


def _combine_quality(resting_level, resting_detail, fvc_assessment, fvc_detail):
    combined_assessment = min((resting_level, fvc_assessment), key=QUALITY_LEVEL_RANK.get)

    if resting_level == "high" and fvc_assessment == "high":
        combined_details = QUALITY_ASSESSMENT_DETAILS["high"]
    elif resting_level == "high":
        combined_details = f"{FVC_LABEL}: {fvc_detail}"
    elif fvc_assessment == "high":
        combined_details = f"{RESTING_LABEL}: {resting_detail}"
    else:
        combined_details = f"{RESTING_LABEL}: {resting_detail} {FVC_LABEL}: {fvc_detail}"

    return combined_assessment, combined_details


# ── JSON serialization (numpy-safe, needed by breath_phase_report /
# experimental_features, ported verbatim from aws_demo/tests/fixtures/generate_fixture.py) ──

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


def upload_result_json(s3_client, bucket, sample_name, fvc_result):
    """Sube el JSON completo del resultado a S3, junto a la imagen de
    resultado (mismo bucket/prefijo `public/inference/`, distinta
    extension). Aditivo — no reemplaza ni cambia lo que ya se escribe en
    DynamoDB, es una salida adicional.
    """
    json_key = f"public/inference/{sample_name}.json"
    body = json.dumps(fvc_result, default=_json_default).encode("utf-8")
    s3_client.put_object(
        Bucket=bucket,
        Key=json_key,
        Body=body,
        ContentType="application/json",
    )
    return json_key


MEASUREMENTS_TABLE = "Measurements-z24biqyk4zffnademfzpwiy3ui-prod"
MEASUREMENTS_BIN_URL_INDEX = "byMeasurementBinUrl"  # GSI confirmado en consola, 2026-08-12 (roadmap.md Fase 13).

EVENT_MEASUREMENT_TABLE = "EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod"
EVENT_MEASUREMENT_COMMENTS_ATTR = "commets"  # SIC -- typo real en la base de datos, no "comments". Ver roadmap.md Fase 12.
EVENT_TYPE_DEMOGRAPHICS = 4  # numero, no string -- confirmado por el usuario.


def get_patient_demographics(sample_name):
    """Lee la demografia real del paciente. 2 pasos, 2 tablas (roadmap.md
    Fase 13 -- corrige la Fase 12, que asumia execution_id como valor de
    busqueda; eso tambien era incorrecto):

    1. Measurements-z24biqyk4zffnademfzpwiy3ui-prod: query por el GSI
       `byMeasurementBinUrl` con measurementBinUrl='measurements/{sample_name}.bin'
       (mismo prefijo que ya usa bin_key en handler(), sin 'public/').
       Toma el 'id' del item encontrado -- ese es el measurementId.
    2. EventMeasurement-z24biqyk4zffnademfzpwiy3ui-prod: NO tiene GSI
       (confirmado en consola, 2026-08-12) -- se hace `scan` con
       FilterExpression por measurementId (el id del paso 1) y
       eventType=4 (numero). Lee 'commets' (SIC, typo real, NO
       'comments') del item encontrado, JSON: {"demo_height_cm":N,
       "demo_weight_kg":N}.

    Fallback a los defaults de produccion (170cm/70kg) si cualquiera de
    los 2 pasos no encuentra nada, o el JSON no es valido.
    """
    try:
        bin_url = sample_name if sample_name.endswith(".bin") else f"{sample_name}.bin"
        measurement_bin_url = f"measurements/{bin_url}"

        measurements_table = dynamodb.Table(MEASUREMENTS_TABLE)
        measurement_resp = measurements_table.query(
            IndexName=MEASUREMENTS_BIN_URL_INDEX,
            KeyConditionExpression=Key("measurementBinUrl").eq(measurement_bin_url),
        )
        measurement_id = measurement_resp["Items"][0]["id"]

        event_table = dynamodb.Table(EVENT_MEASUREMENT_TABLE)
        event_resp = event_table.scan(
            FilterExpression=Attr("measurementId").eq(measurement_id) & Attr("eventType").eq(EVENT_TYPE_DEMOGRAPHICS)
        )
        item = event_resp["Items"][0]

        demo_data = json.loads(item[EVENT_MEASUREMENT_COMMENTS_ATTR])
        height_cm = float(demo_data["demo_height_cm"])
        weight_kg = float(demo_data["demo_weight_kg"])
        return height_cm, weight_kg
    except Exception as e:
        logging.warning(f"[FVC] Could not get patient demographics: {e}. Using defaults.")
        return 170.0, 70.0


# ── Handler ───────────────────────────────────────────────────────────────────

def handler(event, context):
    # Parse SNS event — same structure as rest of pipeline
    event_dict   = json.loads(event['Records'][0]['Sns']['Message'])

    sample_name  = event_dict['sample_name']
    raw_bucket   = event_dict['results_bucket']
    execution_id = event_dict['execution_id']
    redirection  = event_dict.get('redirection')
    table_name   = event_dict['table_name']
    user_id      = event_dict.get('userId', '')

    logging.info(f"[FVC] ── START ── sample={sample_name} execution_id={execution_id} user_id={user_id}")
    logging.info(f"[FVC] Buckets: raw={raw_bucket}")
    logging.info(f"[FVC] Redirection: {redirection}")

    process_table = dynamodb.Table(table_name)

    # ── Patient demographics ───────────────────────────────────────────────────
    # Se busca por sample_name (via Measurements-...-prod -> measurementId ->
    # EventMeasurement-...-prod, eventType=4) -- ver get_patient_demographics()
    # para el detalle del flujo de 2 pasos.
    logging.info(f"[FVC] Fetching patient demographics for sample_name={sample_name}")
    height_cm, weight_kg = get_patient_demographics(sample_name)
    logging.info(f"[FVC] Demographics: height_cm={height_cm} weight_kg={weight_kg}")

    # ── Download .bin from S3 to /tmp ─────────────────────────────────────────
    bin_key  = f"public/measurements/{sample_name}.bin"
    tmp_path = f"/tmp/{sample_name}.bin"

    logging.info(f"[FVC] Downloading s3://{raw_bucket}/{bin_key}")
    try:
        s3_client.download_file(raw_bucket, bin_key, tmp_path)
        file_size = os.path.getsize(tmp_path)
        logging.info(f"[FVC] Download OK — {file_size} bytes")
    except Exception as e:
        logging.error(f"[FVC] Download FAILED: {e}")
        output = {'code': '5010', 'message': f'Failed to download bin: {e}'}
        process_table.update_item(Key={'id': execution_id}, AttributeUpdates={'status': {'Action': 'PUT', 'Value': json.dumps(output)}})
        return [json.dumps(output)]

    # ── FVC inference ─────────────────────────────────────────────────────────
    try:
        logging.info(f"[FVC] Decoding bin file")
        t, internal_mic, external_mic, acc, temp, fs = load_decode_bin(tmp_path)
        logging.info(f"[FVC] Decoded — fs={fs} internal_mic.shape={internal_mic.shape} acc.shape={acc.shape}")

        # Normalizar a g. load_decode_bin() no lo hace (a diferencia de
        # to-integrate/src/read_bin_file.py); extract_fvc_features() y las
        # funciones nuevas (acc_perpendicular_projection, get_fvc_segment_from_acc,
        # breath_phase_report, experimental_features) vienen de to-integrate y
        # asumen acc ya normalizado. Sin esto, acc queda ~16384x mas grande de
        # lo esperado y rompe segmentacion/features/modelo en silencio.
        acc = acc / 16384

        logging.info(f"[FVC] Detrending acoustic bands")
        internal_mic = detrend_acoustic_bands(internal_mic)

        logging.info(f"[FVC] Extracting FVC features")
        features = extract_fvc_features(internal_mic, acc, fs)
        logging.info(f"[FVC] Feature extraction OK — {len(features)} features")
    except FVCSegmentTooShortError as e:
        logging.error(f"[FVC] Segment too short: {e}")
        output = {'code': '5012', 'message': str(e)}
        process_table.update_item(Key={'id': execution_id}, AttributeUpdates={'status': {'Action': 'PUT', 'Value': json.dumps(output)}})
        return [json.dumps(output)]
    except MangoConsensusNotFoundError as e:
        logging.error(f"[FVC] Mango consensus not found: {e}")
        output = {'code': '5013', 'message': str(e)}
        process_table.update_item(Key={'id': execution_id}, AttributeUpdates={'status': {'Action': 'PUT', 'Value': json.dumps(output)}})
        return [json.dumps(output)]
    except Exception as e:
        logging.error(f"[FVC] Feature extraction FAILED: {e}")
        output = {'code': '5011', 'message': f'FVC feature extraction failed: {e}'}
        process_table.update_item(Key={'id': execution_id}, AttributeUpdates={'status': {'Action': 'PUT', 'Value': json.dumps(output)}})
        return [json.dumps(output)]
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
            logging.info(f"[FVC] Temp file deleted")

    logging.info(f"[FVC] Building feature matrix")
    patient_demo = {"demo_height_cm": height_cm, "demo_weight_kg": weight_kg}
    X = pd.DataFrame([{**patient_demo, **features}])
    X = X.drop(columns=["FVC_mic0_raw_FastExhale_Mango_confidence_label"], errors="ignore")
    X = X.reindex(columns=model.feature_names_in_)
    logging.info(f"[FVC] Feature matrix shape={X.shape} — NaN count={X.isna().sum().sum()}")

    logging.info(f"[FVC] Running model inference")
    prediction    = int(model.predict(X)[0])
    probabilities = model.predict_proba(X)[0].tolist()

    logging.info(f"[FVC] ── RESULT ── prediction={prediction} probabilities={probabilities} classes={model.classes_.tolist()}")

    # ── Breath phase / experimental features (aditivo, no bloqueante) ─────────
    # Injertado de to-integrate — no toca la prediccion FVC de arriba, que ya
    # funciona. Si esto falla, la prediccion FVC ya calculada se guarda igual;
    # solo estos 3 campos quedan en None (mismo patron que la generacion de
    # imagen de abajo, que tampoco bloquea el resultado si falla).
    respiratory_movement = None
    exhalation_segment_seconds = None
    breath_phase_result = None
    experimental_features_result = None
    quality = None
    try:
        logging.info(f"[FVC] Computing breath phase / experimental features")

        n_cut = int(30 * fs) # nsamples global para corte de resting y fvc segments

        high_cutoff = 2.4 if fs < 10 else 3.0
        z_perpendicular = acc_perpendicular_projection(acc, fs, low_cutoff=0.08, high_cutoff=high_cutoff)
        z_resting_segment = z_perpendicular[:n_cut]

        result_review = review_resting_quality_light(z_resting_segment, fs)
        result_review = add_quality_description_resting(result_review)
        print(result_review)

        p1, p2, _, quality_info = get_fvc_segment_from_acc(acc, fs=fs, expand_secs=None, high_cutoff=high_cutoff, search_start_sec=n_cut//fs, plot=False)
        is_optimal, stats, _min_entropy_axis = quality_info
        fvc_score = round(stats["confidence_percentage"] / 100, 2)
        fvc_assessment = _quality_assessment(fvc_score)
        fvc_details = QUALITY_ASSESSMENT_DETAILS[fvc_assessment]

        combined_score = round(min(result_review["score"], fvc_score), 2)
        combined_assessment, combined_details = _combine_quality(
            result_review["level"], result_review["description"], fvc_assessment, fvc_details
        )
        quality = {
            "score": combined_score,
            "assessment": combined_assessment,
            "details": combined_details,
            "is_optimal": bool(is_optimal),
        }

        # Corte a 30s (to-integrate/main.py L65-66, unificado con la ventana
        # de busqueda del autosegmentador -- ver search_start_sec en
        # get_fvc_segment_from_acc, Fase 17 Grupo 1) — asume respiracion
        # normal en los primeros 30s de la grabacion. acc trae 1 muestra mas
        # que mic por el hardware (por eso acc[1:] se empareja con
        # internal_mic completo cuando no se trunca); aplicar el mismo
        # limite superior a acc[1:N] y a internal_mic[:N] directamente los
        # desfasa en 1 muestra. Se recorta acc primero (acc_aligned, misma
        # longitud que internal_mic) y LUEGO se aplica el corte de 30s a
        # ambos por igual, para que queden del mismo tamaño con cualquier
        # valor de corte.
        acc_aligned = acc[1:, :]
        breath_phase_result = breath_phase_report(acc_aligned[:n_cut, :], internal_mic[:n_cut, :], fs)
        experimental_features_result = experimental_features(acc_aligned[:n_cut, :], internal_mic[:n_cut, :], fs)

        respiratory_movement = z_perpendicular
        exhalation_segment_seconds = [p1 / fs, p2 / fs]
        logging.info(f"[FVC] Breath phase / experimental features OK")
    except Exception as e:
        logging.warning(f"[FVC] Breath phase / experimental features FAILED (non-blocking): {e}")

    fvc_result = {
        'fvc_prediction':    prediction,
        'fvc_probabilities': probabilities,
        'fvc_classes':       model.classes_.tolist(),
        # Aditivo — nuevo desde la integracion directa de to-integrate.
        # None si el bloque de arriba fallo; los campos existentes de
        # arriba nunca se tocan por esto.
        'respiratory_movement':        respiratory_movement,
        'exhalation_segment_seconds':  exhalation_segment_seconds,
        'breath_phase_report':         breath_phase_result,
        'experimental_features':       experimental_features_result,
        'quality':                     quality,
    }

    # ── Generate and upload result image to S3 ────────────────────────────────
    try:
        import matplotlib.pyplot as plt
        import io

        classes     = model.classes_.tolist()
        labels      = ['Normal' if c == 0 else 'Obstructive' for c in classes]
        colors      = ['#27ae60' if c == 0 else '#e74c3c' for c in classes]
        pred_label  = 'Normal' if prediction == 0 else 'Obstructive'
        pred_color  = '#27ae60' if prediction == 0 else '#e74c3c'

        fig, ax = plt.subplots(figsize=(4, 2.5))
        fig.patch.set_facecolor('#ffffff')
        ax.set_facecolor('#f8f9fa')

        bars = ax.barh(labels, [p * 100 for p in probabilities], color=colors, height=0.4)
        for bar, prob in zip(bars, probabilities):
            ax.text(bar.get_width() + 1, bar.get_y() + bar.get_height() / 2,
                    f'{prob * 100:.1f}%', va='center', fontsize=11, fontweight='bold')

        ax.set_xlim(0, 115)
        ax.set_xlabel('Probability (%)', fontsize=10)
        ax.set_title(f'FVC Prediction: {pred_label}', fontsize=14,
                     fontweight='bold', color=pred_color, pad=14)
        ax.spines[['top', 'right']].set_visible(False)
        ax.tick_params(axis='y', labelsize=11)
        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=120, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)

        img_key = f"public/inference/{sample_name}.png"
        s3_client.put_object(
            Bucket=raw_bucket,
            Key=img_key,
            Body=buf.read(),
            ContentType='image/png',
        )
        logging.info(f"[FVC] Image uploaded — s3://{raw_bucket}/{img_key}")
    except Exception as e:
        logging.warning(f"[FVC] Image generation failed: {e}")

    # ── Upload result JSON to S3 (aditivo, no bloqueante) ─────────────────────
    try:
        json_key = upload_result_json(s3_client, raw_bucket, sample_name, fvc_result)
        logging.info(f"[FVC] Result JSON uploaded — s3://{raw_bucket}/{json_key}")
    except Exception as e:
        logging.warning(f"[FVC] Result JSON upload failed: {e}")

    # ── Write FVC result to ProcessExecution table ────────────────────────────
    try:
        process_table.update_item(
            Key={'id': execution_id},
            AttributeUpdates={
                'fvc_prediction':    {'Action': 'PUT', 'Value': prediction},
                'fvc_probabilities': {'Action': 'PUT', 'Value': json.dumps(probabilities)},
                'fvc_classes':       {'Action': 'PUT', 'Value': json.dumps(model.classes_.tolist())},
                'response':          {'Action': 'PUT', 'Value': json.dumps(fvc_result, default=_json_default)},
            }
        )
        logging.info(f"[FVC] ProcessExecution updated — execution_id={execution_id}")
    except Exception as e:
        logging.warning(f"[FVC] Failed to update ProcessExecution: {e}")

    # ── Forward to orchestrator ───────────────────────────────────────────────
    output = {'code': '2005', 'message': 'FVC inference successfully executed.'}

    if redirection:
        try:
            send_response = sns_client.publish(
                TopicArn=redirection,
                Message=json.dumps({'default': json.dumps(event_dict)}),
                MessageStructure='json'
            )
            if send_response['ResponseMetadata']['HTTPStatusCode'] != 200:
                output = {'code': '5002', 'message': 'FVC done but failed to forward to orchestrator.'}
        except Exception as e:
            logging.error(f"[FVC] SNS publish failed: {e}")

    process_table.update_item(
        Key={'id': execution_id},
        AttributeUpdates={'status': {'Action': 'PUT', 'Value': json.dumps(output)}}
    )

    return [json.dumps(output)]
