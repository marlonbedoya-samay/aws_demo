import numpy as np
from scipy.signal import welch, find_peaks, detrend


def review_resting_quality_light(resting_segment, fs):
    """
    Evalúa la calidad de un segmento de reposo (proyección perpendicular del
    acelerómetro, ya filtrada en banda respiratoria) con tres criterios:

      1. Identificabilidad del respiratory rate (SNR del pico respiratorio
         dominante frente al resto de la banda).
      2. Estabilidad: al dividir en 3 tercios, la frecuencia dominante y el
         rango dinámico no varían de forma significativa.
      3. Presencia de al menos 3 ciclos respiratorios completos.

    Retorna:
        dict con 'score' (global 0-1) y 'details' (sub-scores + métricas).
    """
    # ---------------- Parámetros ajustables ----------------
    PEAK_BAND   = (0.10, 0.60)   # rango plausible del rate en reposo (~6-36 rpm)
    SNR_BAND    = (0.10, 1.00)   # banda para estimar el piso de "ruido"
    SNR_DB_MIN, SNR_DB_MAX = 2.0, 9.0   # mapeo SNR[dB] -> score

    CV_MAX_FREQ = 0.30           # CV de frecuencia entre tercios que da score 0
    CV_MAX_DR   = 0.60           # CV de rango dinámico entre tercios que da score 0
    W_FREQ, W_AMP = 0.6, 0.4     # peso freq vs amplitud dentro de estabilidad

    MIN_CYCLES  = 3              # ciclos requeridos para score 1.0
    MAX_RATE_HZ = 0.60           # rate máx. asumido (para separación mín. de picos)

    W_GLOBAL = np.array([0.40, 0.30, 0.30])  # [snr, estabilidad, ciclos]

    # ---------------- Preparación ----------------
    x = np.asarray(resting_segment, dtype=float).ravel()
    if x.size < int(4 * fs) or not np.all(np.isfinite(x)):
        return {'score': 0.0,
                'details': {'error': 'segmento demasiado corto o inválido',
                            'n_samples': int(x.size)}}
    x = detrend(x)                      # quita offset/tendencia residual
    duration_s = x.size / fs

    def dominant_freq(sig, flow, fhigh, zpad=8):
        """Frecuencia dominante en banda vía FFT con zero-pad + interp. parabólica."""
        sig = sig - sig.mean()
        n = sig.size
        if n < 4:
            return np.nan
        w = np.hanning(n)
        nfft = int(2 ** np.ceil(np.log2(n * zpad)))
        spec = np.abs(np.fft.rfft(sig * w, n=nfft))
        freqs = np.fft.rfftfreq(nfft, d=1 / fs)
        band = (freqs >= flow) & (freqs <= fhigh)
        if not np.any(band):
            return np.nan
        idx = np.where(band)[0]
        k = idx[np.argmax(spec[idx])]
        if 0 < k < spec.size - 1:        # refinamiento sub-bin
            p0, p1, p2 = spec[k - 1], spec[k], spec[k + 1]
            denom = p0 - 2 * p1 + p2
            delta = 0.5 * (p0 - p2) / denom if denom != 0 else 0.0
        else:
            delta = 0.0
        return (k + delta) * (freqs[1] - freqs[0])

    def robust_dynamic_range(sig):
        return np.percentile(sig, 95) - np.percentile(sig, 5)

    # ================= 1. SNR del rate =================
    # nperseg = int(np.clip(round(fs * 15), int(4 * fs), x.size))
    # f, pxx = welch(x, fs=fs, nperseg=nperseg, detrend='linear')
    nperseg = int(np.clip(round(fs * 15), int(4 * fs), x.size))
    noverlap = int(nperseg * 0.85)   # antes: default 50%
    f, pxx = welch(x, fs=fs, nperseg=nperseg, noverlap=noverlap, detrend='linear')
    snr_band = (f >= SNR_BAND[0]) & (f <= SNR_BAND[1])
    peak_band = (f >= PEAK_BAND[0]) & (f <= PEAK_BAND[1])

    fb, pb = f[snr_band], pxx[snr_band]
    kpk = np.argmax(pxx[peak_band])
    f_dom_welch = f[peak_band][kpk]
    kpk_in_band = int(np.argmin(np.abs(fb - f_dom_welch)))   # índice del pico en snr_band

    sig_idx = np.arange(max(0, kpk_in_band - 1), min(fb.size, kpk_in_band + 2))
    noise_idx = np.setdiff1d(np.arange(fb.size), sig_idx)
    p_signal = pb[sig_idx].sum()
    p_noise = pb[noise_idx].sum() if noise_idx.size else np.nan

    snr_db = 10 * np.log10(p_signal / p_noise) if p_noise and p_noise > 0 else -np.inf
    score_snr = float(np.clip((snr_db - SNR_DB_MIN) / (SNR_DB_MAX - SNR_DB_MIN), 0, 1))

    # ================= 2. Estabilidad (3 tercios) =================
    thirds = np.array_split(x, 3)
    freqs_thirds = np.array([dominant_freq(t, *PEAK_BAND) for t in thirds])
    dr_thirds = np.array([robust_dynamic_range(t) for t in thirds])

    def cv(v):
        v = np.asarray(v, float)
        m = np.nanmean(v)
        return np.nan if (not np.isfinite(m) or m == 0) else np.nanstd(v) / abs(m)

    cv_f, cv_dr = cv(freqs_thirds), cv(dr_thirds)
    score_f = 0.0 if np.isnan(cv_f) else float(np.clip(1 - cv_f / CV_MAX_FREQ, 0, 1))
    score_a = 0.0 if np.isnan(cv_dr) else float(np.clip(1 - cv_dr / CV_MAX_DR, 0, 1))
    score_stability = float(W_FREQ * score_f + W_AMP * score_a)

    # ================= 3. Ciclos respiratorios completos =================
    std = x.std()
    min_dist = max(1, int(fs / MAX_RATE_HZ))
    peaks, _ = find_peaks(x, distance=min_dist, prominence=0.5 * std)
    n_cycles_peaks = int(peaks.size)

    f_dom_full = dominant_freq(x, *PEAK_BAND)
    n_cycles_freq = float(f_dom_full * duration_s) if np.isfinite(f_dom_full) else np.nan
    score_cycles = float(np.clip(n_cycles_peaks / MIN_CYCLES, 0, 1))

    # ================= Score global =================
    subs = np.array([score_snr, score_stability, score_cycles])
    score_global = float(np.dot(W_GLOBAL, subs))

    return {
        'score': round(score_global, 3),
        'details': {
            'snr': {
                'score': round(score_snr, 3),
                'snr_db': round(float(snr_db), 2) if np.isfinite(snr_db) else None,
                'f_dominant_hz': round(float(f_dom_welch), 4),
                'f_dominant_bpm': round(float(f_dom_welch) * 60, 1),
            },
            'stability': {
                'score': round(score_stability, 3),
                'score_freq': round(score_f, 3),
                'score_amplitude': round(score_a, 3),
                'cv_freq': None if np.isnan(cv_f) else round(float(cv_f), 3),
                'cv_dynamic_range': None if np.isnan(cv_dr) else round(float(cv_dr), 3),
                'freqs_thirds_hz': [round(float(v), 4) for v in freqs_thirds],
                'dynamic_ranges_thirds': [round(float(v), 5) for v in dr_thirds],
            },
            'cycles': {
                'score': round(score_cycles, 3),
                'n_cycles_peaks': n_cycles_peaks,
                'n_cycles_freq_est': None if np.isnan(n_cycles_freq) else round(n_cycles_freq, 2),
                'duration_s': round(float(duration_s), 2),
            },
        },
    }


def add_quality_description_resting(result):
    """
    Takes the dict returned by `review_resting_quality_light` and adds
    two fields:
      - 'level': 'high' | 'medium' | 'low'
      - 'description': non-technical text explaining the main issue
                        (empty if level == 'high')

    Does not modify the original dict; returns a new one.
    """
    HIGH_THRESHOLD = 0.7
    MEDIUM_THRESHOLD = 0.5

    # Non-technical messages per criterion (the "weakest link")
    ISSUE_MESSAGES = {
        'snr': {
            'medium': "The breathing pattern is noticeable, but with some "
                      "interference that makes it harder to identify clearly.",
            'low': "We couldn't clearly identify a breathing pattern in this "
                   "segment; there's too much background interference.",
        },
        'stability': {
            'medium': "The breathing rhythm shifted somewhat over the segment, "
                      "which reduces the reliability of the measurement.",
            'low': "The breathing rhythm changed significantly during the "
                   "segment, so it can't be considered stable.",
        },
        'cycles': {
            'medium': "Only a few complete breathing cycles were detected, "
                      "which limits how reliable the result is.",
            'low': "Not enough complete breathing cycles were detected to "
                   "confidently evaluate this segment.",
        },
    }

    # Friendly labels for referring to the criterion (e.g. for logging or a
    # more detailed UI)
    ISSUE_LABELS = {
        'snr': 'clarity of the breathing signal',
        'stability': 'stability of the breathing rhythm',
        'cycles': 'number of breathing cycles detected',
    }

    out = dict(result)  # shallow copy, don't mutate the original
    score = out.get('score', 0.0)
    details = out.get('details', {})

    # Invalid segment case (e.g. 'error' in details, no sub-scores)
    if 'snr' not in details or 'stability' not in details or 'cycles' not in details:
        out['level'] = 'low'
        out['description'] = ("We couldn't evaluate the quality of this segment "
                               "(insufficient or invalid data).")
        return out

    # ---------------- Qualitative level ----------------
    if score > HIGH_THRESHOLD:
        level = 'high'
    elif score >= MEDIUM_THRESHOLD:
        level = 'medium'
    else:
        level = 'low'

    out['level'] = level

    if level == 'high':
        out['description'] = ""
        return out

    # ---------------- Identify the weakest link ----------------
    sub_scores = {
        'snr': details['snr']['score'],
        'stability': details['stability']['score'],
        'cycles': details['cycles']['score'],
    }
    weakest_item = min(sub_scores, key=sub_scores.get)

    severity = 'low' if level == 'low' else 'medium'
    out['description'] = ISSUE_MESSAGES[weakest_item][severity]
    out['weakest_item'] = weakest_item  # optional: useful for debugging/UI

    return out