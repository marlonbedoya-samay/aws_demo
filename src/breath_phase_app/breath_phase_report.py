"""
Breath-Phase / respiratory-cycle report — standalone version.

Core function `breath_phase_report(acc, mic, fs, ...)` takes ALREADY-DECODED
accelerometer (Nx3) and microphone (Nx bands) signals directly. It does not
care where they came from (a .pkl, an .h5, a decoded RespiraLabs .bin, a live
buffer, etc) — see main.py for where to plug in your own data acquisition.

It uses the self-contained DSP core in breath_phase_core.py (extracted
verbatim from the validated Met_Rest_phaselocked.py / Met_Rest_multiaxis.py
visualizers, no behavior change) to:

  1) recombine the 3 accel axes into ONE respiratory reference via PCA
     (hardcoded — breath_phase_core.respiratory_component, method="pca"),
  2) compute the peak-anchored respiratory phase (Breath Phase) from that
     PCA reference,
  3) return a JSON-serializable dict with metadata + per-sample arrays,
     structured for direct use by a front-end (see payload comments below).
     Callers that want the PNG report / files on disk are responsible for
     rendering and saving it themselves.
"""
from __future__ import annotations
import json

import numpy as np

try:
    from . import breath_phase_core as core
except ImportError:
    import breath_phase_core as core


def breath_phase_report(acc, mic, fs, title="recording"):
    """Compute Breath Phase + respiratory cycle from decoded accel/mic signals.

    Parameters
    ----------
    acc : ndarray (n, 3)   decoded accelerometer, one row per sample
    mic : ndarray (n, B) or None   decoded microphone spectrogram (bands), same
          sample grid as acc. Only used for the breath-phase map / mic
          diagnostics — phase itself is derived from accel.
    fs : float              sample rate (Hz), shared by acc and mic
    title : str               label stored in the returned payload

    Returns
    -------
    payload : dict   JSON-serializable dict (see comments below)
    """
    acc = np.asarray(acc, dtype=np.float64)
    n = len(acc)
    t = np.arange(n) / fs

    sig_axis, pca_diag = core.respiratory_component(acc, fs, method="pca")
    axis_label = f"PCA comp{pca_diag['best_comp']}"

    phi, f_inst, sig_filt, peaks, fallback = core.respiratory_phase(sig_axis, fs)
    troughs = core.detect_troughs(sig_filt, fs)

    # Display-only phase shift: respiratory_phase() anchors 0%/100% at the
    # PEAK (robust peak-detection), which by the chest-expansion assumption
    # is end-of-inhalation — so a 0->100% map reads exhalation-then-inhalation.
    # To read the more intuitive inhalation-then-exhalation left to right,
    # shift the ORIGIN to the trough (start of inhalation) instead. This only
    # changes where we call "0%" for plotting/JSON — phi itself, peaks and
    # the underlying phase computation are untouched.
    raw_wrapped_pct = np.mod(phi, 2 * np.pi) / (2 * np.pi) * 100.0
    trans_pct_raw = (float(np.median(raw_wrapped_pct[troughs])) if len(troughs) else None)
    phase_shift_pct = trans_pct_raw if trans_pct_raw is not None else 0.0
    phi_shifted = phi - 2 * np.pi * phase_shift_pct / 100.0
    wrapped_pct = np.mod(phi_shifted, 2 * np.pi) / (2 * np.pi) * 100.0
    # new boundary: inhalation [0, new_trans], exhalation [new_trans, 100]
    trans_pct = (100.0 - trans_pct_raw) if trans_pct_raw is not None else None

    breath_periods_s = np.diff(peaks) / fs if len(peaks) > 1 else np.array([])
    bpm_per_breath = 60.0 / breath_periods_s if len(breath_periods_s) else np.array([])

    # Raw per-breath rate is naturally jittery breath-to-breath (respiratory
    # sinus arrhythmia, brief holds) and single outlier breaths (a cough, a
    # sigh, a movement artifact) can spike it. A Hampel filter is used instead
    # of a blanket rolling median/mean/EMA: it leaves every NON-outlier breath
    # exactly as measured and only replaces breaths that deviate from their
    # neighborhood by >3 robust-scaled MADs. window=3 (not 5): short
    # recordings yield very few breaths, and a 3-breath neighborhood still
    # gives each point at least one neighbor on each side.
    if len(bpm_per_breath) >= 1:
        filtered_bpm, is_outlier = core.hampel_filter(bpm_per_breath, window=3, n_sigmas=3.0)
    else:
        filtered_bpm, is_outlier = np.array([]), np.array([], dtype=bool)

    # Breath-phase map data (acoustic bin x % of respiratory cycle). 0% is the
    # trough (start of inhalation, min chest extension), so INHALATION runs
    # 0%->trans_pct, EXHALATION trans_pct->100% (see shift above).
    B = None
    edges = counts = pr = None
    if mic is not None:
        mic_arr = np.asarray(mic, dtype=np.float64)
        full_mask = np.ones(n, dtype=bool)
        pr, edges, counts = core.phase_resolved_map(mic_arr, phi_shifted, fs, full_mask,
                                                      n_phase_bins=24)
        B = mic_arr.shape[1]

    # ---- payload ----------------------------------------------------
    # Front-end usage:
    #   - time_s / breath_phase_pct / f_inst_hz: scrub/animate a live respiratory
    #     cursor (same length, same sample grid as the recording).
    #   - phase_regions: which %-range of EVERY cycle is exhalation vs inhalation
    #     (derived once here from the trough; apply it to breath_phase_pct % on
    #     the client — no need to recompute troughs there).
    #   - peaks / troughs: timestamps of each detected breath extremum, for
    #     tick marks or per-breath event markers.
    #   - breath_phase_map: the exact matrix behind the PNG heatmap, so the
    #     client can redraw/re-color it interactively instead of embedding the
    #     static image (null if no mic signal was given).
    mic_info = None
    if mic is not None:
        mic_arr2 = np.asarray(mic, dtype=np.float64)
        mic_info = {"n_samples": int(mic_arr2.shape[0]),
                    "n_bands": int(mic_arr2.shape[1]) if mic_arr2.ndim > 1 else 1}

    phase_regions = None
    if trans_pct is not None:
        phase_regions = {
            "inhalation_pct": [0.0, trans_pct],
            "exhalation_pct": [trans_pct, 100.0],
            "note": ("breath_phase_pct here is SHIFTED from the raw phase "
                     "respiratory_phase() computes: 0%/100% is displayed at "
                     "the TROUGH (min chest extension = start of inhalation), "
                     "not at the peak, so the map/JSON read inhalation-then-"
                     "exhalation left to right. phase_rad_unwrapped below is "
                     "shifted by the same amount, for consistency. The peak "
                     "(raw phase 0%) sits at exhalation_pct[1]==inhalation_pct[0] "
                     f"({trans_pct:.1f}% on this shifted axis). Chest-expansion-"
                     "at-peak polarity is still an assumption — axis polarity "
                     "is otherwise ambiguous without an external reference."),
        }

    breath_phase_map = None
    if mic is not None:
        breath_phase_map = {
            "n_acoustic_bins": int(B),
            "n_phase_bins": int(len(counts)),
            "phase_bin_edges_pct": [float(e * 100) for e in edges],
            "counts_per_phase_bin": [int(c) for c in counts],
            "matrix": [[float(v) for v in row] for row in pr],
            "matrix_layout": "rows=acoustic_bin (0=bottom), cols=phase_bin (0-100% of cycle)",
        }

    payload = {
        "title": title,
        "fs_hz": fs,
        "n_samples": n,
        "mic": mic_info,
        "chosen_reference": axis_label,
        "pca_diagnostics": pca_diag,
        "fallback_constant_freq": bool(fallback),
        "n_breaths_detected": int(len(peaks)),
        "breath_rate_bpm": {
            "mean": float(np.mean(bpm_per_breath)) if len(bpm_per_breath) else None,
            "std": float(np.std(bpm_per_breath)) if len(bpm_per_breath) else None,
            "per_breath": [float(x) for x in bpm_per_breath],
            "filtered_bpm": [float(x) for x in filtered_bpm],
            "is_outlier": [bool(x) for x in is_outlier],
        },
        "peaks": {
            "sample_idx": [int(p) for p in peaks],
            "time_s": [float(p / fs) for p in peaks],
        },
        "troughs": {
            "sample_idx": [int(x) for x in troughs],
            "time_s": [float(x / fs) for x in troughs],
        },
        "phase_regions": phase_regions,
        "breath_phase_map": breath_phase_map,
        "time_s": [float(x) for x in t],
        "breath_phase_pct": [float(x) for x in wrapped_pct],
        "phase_rad_unwrapped": [float(x) for x in phi_shifted],
        "f_inst_hz": [float(x) for x in f_inst],
    }
    print(f"reference={axis_label} breaths={len(peaks)} fallback={fallback}")

    return payload


def experimental_features(acc, mic, fs, cycle_mask="valid_cycles", out=None):
    """EXPERIMENTAL, separate from breath_phase_report() by design — none of
    this changes the frozen breath-phase-map / breathing-rate report above.

    Reports exactly ONE number per feature (3 total) — the single metric
    resting_audit (PCSI project) itself tracked per family in its
    features_registry.jsonl, not the full sub-metric dict. Each is reported
    as a HYPOTHESIS about what it captures and how to read its value, not a
    settled diagnostic claim:

      ffrac_hi   Fraction (0-1) of the respiration-locked acoustic signal
                 that is "flow" (quadrature component, air movement/sound)
                 vs "mechanical" (in-phase, chest position/motion). Hypothesis:
                 a cleaner/less obstructed airway may shift this ratio.
                 resting_audit FINDINGS.md #1: partial r=-0.30 vs FEV1% in
                 COPD (n=116), survives adversarial verification.
      plv        Phase-locking value (0-1) of the dominant acoustic band to
                 the respiratory phase — 0 = no synchrony with breathing,
                 1 = perfectly locked to every breath. Hypothesis: captures
                 WHETHER a real mechanical/acoustic coupling to respiration
                 exists at all, not necessarily its clinical severity.
                 resting_audit FINDINGS.md #8 found it did not separate
                 COPD severity once composition was controlled for.
      harB_correlation_std  Cycle-to-cycle variability (std) of a texture
                 metric (spatial correlation) of the reconstructed acoustic
                 pattern across the breath cycle. Hypothesis: more variable
                 texture between breaths may reflect a less uniform airflow
                 pattern. resting_audit FINDINGS.md #7: r=-0.45 vs RV/TLC in
                 Smoker (n=54); flagged for replication after adversarial
                 review.

    cycle_mask : 'valid_cycles' (periodic + shape-matched, recommended) |
                 'periodic' | 'none' (every sample, no gating)
    out : if given, also writes "<out>_experimental.json"

    Returns the payload dict (always), regardless of `out`.
    """
    acc = np.asarray(acc, dtype=np.float64)
    mic = np.asarray(mic, dtype=np.float64)
    sig_axis, pca_diag = core.respiratory_component(acc, fs, method="pca")
    kept, mask, peaks, n_periodic = core.build_cycle_mask(sig_axis, fs, mode=cycle_mask)

    payload = {
        "status_note": ("Ported from resting_audit (PCSI project) leads — "
                         "family-FDR corrected, NOT global-FDR (0 features "
                         "there survive global FDR across ~10,206 tests). "
                         "These are exploratory leads, not established "
                         "biomarkers. See FINDINGS.md."),
        "cycle_mask": {
            "mode": cycle_mask,
            "n_periodic_cycles": int(n_periodic),
            "n_valid_cycles": int(len(kept)),
            "frac_valid_time": float(mask.mean()),
        },
    }

    if len(kept) < core.CYCLE_MIN_RUN:
        payload["error"] = (f"fewer than {core.CYCLE_MIN_RUN} valid cycles "
                             f"({len(kept)}) — no feature computed")
        if out:
            with open(f"{out}_experimental.json", "w") as fh:
                json.dump(payload, fh, indent=2)
        return payload

    ffrac_hi = core.iq_features(mic, sig_axis, mask, fs)["ffrac_hi"]
    plv = core.plv_features(mic, sig_axis, mask, fs)["plv"]
    har = core.haralick_features(mic, sig_axis, fs, kept)
    har_val = har.get("harB_correlation_std") if har is not None else None

    payload["ffrac_hi"] = {
        "value": ffrac_hi,
        "captures": "fraction (0-1) of the respiration-locked acoustic "
                    "signal that is 'flow' vs 'mechanical' — higher may mean "
                    "more clean airflow is acoustically detectable",
        "status": "candidate_hypothesis",
        "evidence": "resting_audit FINDINGS.md #1, partial r=-0.30 vs FEV1% "
                    "in COPD (n=116), survives adversarial verification",
    }
    payload["plv"] = {
        "value": plv,
        "captures": "phase-locking value (0=no synchrony, 1=perfectly "
                    "locked to every breath) — whether an acoustic-"
                    "respiratory coupling exists at all",
        "status": "exploratory_hypothesis",
        "evidence": "resting_audit FINDINGS.md #8: did not separate COPD "
                    "severity once composition was controlled for — may "
                    "still capture coupling presence/strength generically.",
    }
    payload["harB_correlation_std"] = {
        "value": har_val,
        "captures": "cycle-to-cycle variability of acoustic texture across "
                    "the breath — higher may mean less uniform airflow "
                    "pattern between breaths",
        "status": "exploratory_hypothesis",
        "evidence": "resting_audit FINDINGS.md #7, r=-0.45 vs RV/TLC in "
                    "Smoker (n=54); flagged for replication after "
                    "adversarial review.",
    }
    if har_val is None:
        payload["harB_correlation_std"]["error"] = "not enough footprintable cycles"

    if out:
        json_path = f"{out}_experimental.json"
        with open(json_path, "w") as fh:
            json.dump(payload, fh, indent=2)
        print(f"saved {json_path}")

    print(f"experimental features: mask={cycle_mask} valid_cycles={len(kept)}/{n_periodic} "
          f"ffrac_hi={ffrac_hi:.3f} plv={plv:.3f} "
          f"harB_correlation_std={har_val if har_val is None else f'{har_val:.3f}'}")
    return payload