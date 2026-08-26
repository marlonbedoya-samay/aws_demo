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
  3) save a PNG with two panels:
       - breath-phase map: mean acoustic energy per (acoustic bin x % of
         respiratory cycle), with an exhalation/inhalation ribbon
       - real breathing rate (per-breath, from accel) over time, with mean
  4) save a JSON with metadata + per-sample arrays, structured for direct use
     by a front-end (see payload comments below).
"""
from __future__ import annotations
import json

import numpy as np
import matplotlib.pyplot as plt

try:
    from . import breath_phase_core as core
except ImportError:
    import breath_phase_core as core


def _debug_panel(acc, fs, pca_diag, out):
    """3 raw axes + 3 PCA components with concentration/var annotated and the
    chosen component highlighted — shows exactly where/why PCA picked it."""
    Xf = core._bandpass_axes(acc, fs, core.BREATH_BAND)
    comps, loadings, var = core._decompose(Xf, "pca")
    concs = np.array([core._band_concentration(comps[:, k], fs, core.BREATH_BAND)
                      for k in range(comps.shape[1])])
    best = pca_diag["best_comp"]
    n = len(acc)
    t = np.arange(n) / fs

    fig, axes = plt.subplots(2, 3, figsize=(15, 6), sharex=True)
    labels = "xyz"
    for j in range(acc.shape[1]):
        axes[0, j].plot(t, Xf[:, j], lw=0.8, color="0.3")
        axes[0, j].set_title(f"raw axis {labels[j]} (bandpassed)", fontsize=9)
    for k in range(comps.shape[1]):
        ax = axes[1, k]
        hl = (k == best)
        ax.plot(t, comps[:, k], lw=1.4 if hl else 0.8,
                color="#d62728" if hl else "0.3")
        ax.set_title(f"PCA comp{k}{'  <- CHOSEN' if hl else ''}\n"
                     f"concentration={concs[k]:.4f}  var_explained={var[k]:.2f}",
                     fontsize=9, color="#d62728" if hl else "black")
        ax.set_xlabel("time (s)", fontsize=8)
    fig.suptitle("Debug: axis/component selection "
                 f"(stability of chosen direction across 4 segments = "
                 f"{pca_diag['stability']:.2f})", fontsize=10)
    fig.tight_layout()
    debug_path = f"{out}_debug.png"
    fig.savefig(debug_path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"saved {debug_path}")
    return debug_path


def breath_phase_report(acc, mic, fs, out="breath_phase", title="recording",
                         debug=False):
    """Compute Breath Phase + respiratory cycle from decoded accel/mic signals.

    Parameters
    ----------
    acc : ndarray (n, 3)   decoded accelerometer, one row per sample
    mic : ndarray (n, B) or None   decoded microphone spectrogram (bands), same
          sample grid as acc. Only used for the breath-phase map / mic
          diagnostics — phase itself is derived from accel.
    fs : float              sample rate (Hz), shared by acc and mic
    out : str                output basename -> <out>.png / <out>.json
    title : str               label (not shown in plot titles by design)
    debug : bool              also save <out>_debug.png (axis/component pick)

    Returns
    -------
    (png_path, json_path) or (png_path, json_path, debug_path) if debug=True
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

    fig, (ax_map, ax_rate) = plt.subplots(2, 1, figsize=(9, 8))

    # Panel 1 — breath-phase map (acoustic bin x % of respiratory cycle).
    # 0% is now the trough (start of inhalation, min chest extension), so
    # INHALATION runs 0%->trans_pct, EXHALATION trans_pct->100% (see shift above).
    B = None
    edges = counts = pr = None
    if mic is not None:
        mic_arr = np.asarray(mic, dtype=np.float64)
        full_mask = np.ones(n, dtype=bool)
        pr, edges, counts = core.phase_resolved_map(mic_arr, phi_shifted, fs, full_mask,
                                                      n_phase_bins=24)
        B = mic_arr.shape[1]
        top = B - 0.5
        border_top = float(B)                        # axes frame closes here (~10), not at the ribbon
        outer_lo, outer_hi = top + 1.4, top + 2.6     # ribbon drawn ABOVE the border, unclipped
        ax_map.set_ylim(-0.5, border_top)

        ax_map.imshow(pr, aspect="auto", origin="lower",
                      extent=(0, 100, -0.5, top),
                      interpolation="nearest", cmap="jet")
        # centers = (edges[:-1] + edges[1:]) / 2 * 100
        # step = max(1, len(counts) // 8)
        # for xc, c in list(zip(centers, counts))[::step]:
        #     ax_map.text(xc, top + 0.3, str(c), fontsize=6, ha="center",
        #                 va="bottom", clip_on=False, color="0.2")
        if trans_pct is not None:
            inh_color, exh_color = "#9467bd", "#2ca02c"

            # outer ribbon only — thin colored bar OUTSIDE the data area, so the
            # heatmap's own color tones (acoustic energy) are never tinted.
            ax_map.add_patch(plt.Rectangle((0, outer_lo), trans_pct, outer_hi - outer_lo,
                                           color=inh_color, alpha=0.4, clip_on=False, zorder=7))
            ax_map.add_patch(plt.Rectangle((trans_pct, outer_lo), 100 - trans_pct, outer_hi - outer_lo,
                                           color=exh_color, alpha=0.4, clip_on=False, zorder=7))
            ax_map.text(trans_pct / 2, (outer_lo + outer_hi) / 2, "inhalation", fontsize=10,
                        ha="center", va="center", color="white", fontweight="bold", zorder=8)
            ax_map.text((trans_pct + 100) / 2, (outer_lo + outer_hi) / 2, "exhalation", fontsize=10,
                        ha="center", va="center", color="white", fontweight="bold", zorder=8)

            ax_map.plot([trans_pct, trans_pct], [-0.5, outer_hi + 0.3], color="k",
                        ls=":", lw=2.6, alpha=0.9, clip_on=False, zorder=9)
            ax_map.text(trans_pct, outer_hi + 0.35,
                        f"{trans_pct:.0f}% — inhale↔exhale switch",
                        fontsize=8, color="k", ha="center", va="bottom",
                        fontweight="bold", fontfamily=["Inter", "DejaVu Sans", "sans-serif"],
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="0.3", alpha=0.9), zorder=9)
        # ax_map.set_title(f"breath-phase map  (N/bin: {counts.min()}–{counts.max()})",
        #                   fontsize=10, pad=14)
        ax_map.set_title("breath-phase map", fontsize=10, pad=95)
    else:
        ax_map.set_title("breath-phase map — no mic signal provided", fontsize=10)
    ax_map.set_xlabel("% of respiratory cycle")
    ax_map.set_ylabel("acoustic bin")

    # Panel 2 — breathing rate (per-breath, from accel), over time.
    # Raw per-breath rate is naturally jittery breath-to-breath (respiratory
    # sinus arrhythmia, brief holds) and single outlier breaths (a cough, a
    # sigh, a movement artifact) can spike it. A Hampel filter is used instead
    # of a blanket rolling median/mean/EMA: it leaves every NON-outlier breath
    # exactly as measured (no staircase distortion of the real trend) and
    # only replaces breaths that deviate from their neighborhood by >3
    # robust-scaled MADs — i.e. it corrects spurious breaths, not the genuine
    # signal. window=3 (not 5): short recordings (e.g. ~10s) yield very few
    # breaths, and a 3-breath neighborhood still gives each point at least
    # one neighbor on each side without needing 5 breaths to exist at all.
    mean_bpm = float(np.mean(bpm_per_breath)) if len(bpm_per_breath) else float("nan")
    ax_rate.plot(t, f_inst * 60, color="#aaa", lw=0.8,
                drawstyle="steps-post", zorder=2)
    if len(bpm_per_breath) >= 1:
        mid_t = (peaks[:-1] + peaks[1:]) / 2 / fs   # one point per breath interval
        hampel_win = 3
        filtered_bpm, is_outlier = core.hampel_filter(bpm_per_breath, window=hampel_win, n_sigmas=3.0)
        ax_rate.plot(mid_t, filtered_bpm, color="#1f4e8c", lw=2.2, zorder=3)
    ax_rate.axhline(mean_bpm, color="#d62728", lw=1.5, ls="--", zorder=1)
    ax_rate.text(t[-1], mean_bpm, f"  {mean_bpm:.1f}", color="#d62728",
                 fontsize=9, fontweight="bold", ha="left", va="center", clip_on=False, zorder=5)
    ax_rate.set_title("Breathing rate"
                       + ("  [fallback: FFT-constant phase, <3 peaks]" if fallback else ""),
                       fontsize=10)
    ax_rate.set_ylabel("breaths/min")
    ax_rate.set_xlabel("time (s)")
    ax_rate.set_xlim(t[0], t[-1])

    fig.tight_layout()
    png_path = f"{out}.png"
    fig.savefig(png_path, dpi=140, bbox_inches="tight")
    plt.close(fig)

    # ---- json -----------------------------------------------------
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
    json_path = f"{out}.json"
    with open(json_path, "w") as fh:
        json.dump(payload, fh, indent=2)

    print(f"reference={axis_label} breaths={len(peaks)} fallback={fallback}")
    print(f"saved {png_path}")
    print(f"saved {json_path}")

    if debug:
        debug_path = _debug_panel(acc, fs, pca_diag, out)
        return png_path, json_path, debug_path
    return png_path, json_path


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