"""
Self-contained respiratory-phase DSP core.

Extracted verbatim (same math, no behavior change) from the validated
Met_Rest_phaselocked.py / Met_Rest_multiaxis.py visualizers, so this project
can run standalone without importing their GUI/app code or their pkl-indexing
data loader.

Functions:
  respiratory_component  -- recombine 3 accel axes into 1 respiratory reference (PCA)
  respiratory_phase       -- peak-anchored (RETROICOR-style) phase from that reference
  detect_troughs          -- the OTHER chest-motion extremum (approx exhale<->inhale turn)
  phase_resolved_map      -- mic energy per (acoustic bin x % of respiratory cycle)
"""
from __future__ import annotations
import warnings

import numpy as np
from scipy.signal import butter, filtfilt, sosfiltfilt, find_peaks
from sklearn.decomposition import PCA, FastICA

BREATH_BAND = (0.1, 0.8)  # Hz = 6-48 breaths/min


# ---------------------------------------------------------------------------
# Multi-axis respiratory reference (PCA recombination of x/y/z)
# ---------------------------------------------------------------------------

def _band_concentration(sig, fs, band=BREATH_BAND):
    """Fraction of breathing-band spectral mass at its single strongest bin.
    High = a clean, narrow-band respiratory oscillation; low = broadband/noisy."""
    x = np.asarray(sig, float)
    x = x - x.mean()
    fft = np.abs(np.fft.rfft(x))
    freqs = np.fft.rfftfreq(len(x), d=1 / fs)
    m = (freqs >= band[0]) & (freqs <= band[1])
    fb = fft * m
    return float(fb.max() / (fb.sum() + 1e-10))


def _bandpass_axes(acc, fs, band=BREATH_BAND, order=4):
    """Zero-phase bandpass every accel axis to the breathing band."""
    nyq = fs / 2.0
    b, a = butter(order, [band[0] / nyq, band[1] / nyq], btype="band")
    return filtfilt(b, a, acc - acc.mean(axis=0), axis=0)


def _decompose(Xf, method):
    """Return (components (n,k), loadings (k,3), var_frac (k,)) for PCA or ICA."""
    if method == "pca":
        dec = PCA(n_components=3)
        comps = dec.fit_transform(Xf)
        return comps, dec.components_, dec.explained_variance_ratio_
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for k in (3, 2):
            try:
                dec = FastICA(n_components=k, whiten="unit-variance",
                              random_state=0, max_iter=2000)
                comps = dec.fit_transform(Xf)
                var = np.var(comps, axis=0)
                return comps, dec.mixing_.T, var / (var.sum() + 1e-12)
            except Exception:
                continue
    raise RuntimeError("ICA failed to converge")


def respiratory_component(acc, fs, method="pca", band=BREATH_BAND):
    """One 1-D respiratory signal recombined from all 3 accel axes.

    method : 'pca' | 'ica'
    Returns (sig_1d, diag) where diag has:
      concentration  breathing-band peakedness of the chosen component (the judge)
      var_explained  variance fraction carried by the chosen component
      stability      mean |cos| of the chosen loading direction re-estimated over
                     4 time segments (1 = the mixing is stationary across the record)
      best_comp      index of the chosen component
    """
    Xf = _bandpass_axes(acc, fs, band)
    n = Xf.shape[0]
    comps, loadings, var = _decompose(Xf, method)
    concs = np.array([_band_concentration(comps[:, k], fs, band)
                      for k in range(comps.shape[1])])
    best = int(np.argmax(concs))
    base = loadings[best] / (np.linalg.norm(loadings[best]) + 1e-12)

    dirs = []
    for i in range(4):
        seg = Xf[i * n // 4:(i + 1) * n // 4]
        if len(seg) < 10:
            continue
        try:
            _, L, _ = _decompose(seg, method)
            dirs.append(max(abs(np.dot(base, l / (np.linalg.norm(l) + 1e-12))) for l in L))
        except Exception:
            pass

    diag = {"concentration": float(concs[best]),
            "var_explained": float(var[best]),
            "stability": float(np.mean(dirs)) if dirs else np.nan,
            "best_comp": best}
    return comps[:, best], diag


# ---------------------------------------------------------------------------
# Peak-anchored respiratory phase
# ---------------------------------------------------------------------------

def respiratory_phase(accel_axis, fs):
    """Peak-anchored (RETROICOR-style) respiratory phase from one 1-D signal.

    Each breath is detected (find_peaks on the bandpassed signal) and phi ramps
    linearly 0 -> 2*pi between consecutive inspiratory peaks. This anchors the
    reference to real breaths, so it is robust to noise and rate changes.

    Returns (phi, f_inst_hz, sig_filt, peaks, fallback):
      phi       continuous (unwrapped) respiratory phase, phi=0 at each peak
      f_inst    per-breath frequency (Hz), piecewise-constant = 1/period
      sig_filt  bandpassed breathing signal
      peaks     sample indices of detected breaths (for QC display)
      fallback  True if too few peaks -> constant-frequency fallback used
    """
    b, a = butter(2, list(BREATH_BAND), btype="bandpass", fs=fs)
    sig = filtfilt(b, a, accel_axis - np.mean(accel_axis))
    n = len(sig)
    t = np.arange(n) / fs
    std = sig.std() + 1e-9

    peaks, _ = find_peaks(sig, distance=int(0.5 * fs), prominence=0.3 * std)

    if len(peaks) < 3:
        fft = np.abs(np.fft.rfft(sig))
        freqs = np.fft.rfftfreq(n, d=1 / fs)
        band = (freqs >= BREATH_BAND[0]) & (freqs <= BREATH_BAND[1])
        f0 = freqs[np.argmax(fft * band)]
        phi = 2 * np.pi * f0 * t
        return phi, np.full(n, f0), sig, peaks, True

    phi = np.empty(n)
    f_inst = np.empty(n)
    for i in range(len(peaks) - 1):
        s, e = peaks[i], peaks[i + 1]
        phi[s:e] = 2 * np.pi * (i + (np.arange(s, e) - s) / (e - s))
        f_inst[s:e] = fs / (e - s)
    p0 = peaks[1] - peaks[0]
    phi[:peaks[0]] = 2 * np.pi * ((np.arange(0, peaks[0]) - peaks[0]) / p0)
    f_inst[:peaks[0]] = fs / p0
    pl = peaks[-1] - peaks[-2]
    seg = np.arange(peaks[-1], n)
    phi[peaks[-1]:] = 2 * np.pi * ((len(peaks) - 1) + (seg - peaks[-1]) / pl)
    f_inst[peaks[-1]:] = fs / pl
    return phi, f_inst, sig, peaks, False


def detect_troughs(sig_filt, fs):
    """Local minima of the bandpassed breathing signal (same detection params
    as the peaks in respiratory_phase). Marks the OTHER chest-motion extremum —
    the approximate inhale<->exhale turnover opposite phase=0%/100%. Polarity
    (which extremum is inhale vs exhale) is axis-dependent, so this only marks
    WHERE the switch happens, not which direction."""
    std = sig_filt.std() + 1e-9
    troughs, _ = find_peaks(-sig_filt, distance=int(0.5 * fs), prominence=0.3 * std)
    return troughs


# ---------------------------------------------------------------------------
# Breath-phase-resolved acoustic map
# ---------------------------------------------------------------------------

def phase_resolved_map(mic_spec, phi, fs, mask, n_phase_bins=24):
    """Mean (highpassed) acoustic energy per acoustic-bin x respiratory-phase-bin.

    Answers: at which point of the breath (0-100%) does each band light up?
    Returns (B, n_phase_bins), the phase-bin edges in cycle fraction [0,1], and
    counts (n_phase_bins,) = number of DISTINCT breaths contributing to each
    phase bin (same for every acoustic bin, since it only depends on timing) —
    the true sample size behind each column's average.
    """
    n, B = mic_spec.shape
    nyq = fs / 2.0
    sos_hp = butter(2, min(0.02, nyq * 0.4) / nyq, btype="high", output="sos")
    wrapped = np.mod(phi, 2 * np.pi) / (2 * np.pi)
    breath_idx = np.floor(phi / (2 * np.pi)).astype(int)
    edges = np.linspace(0, 1, n_phase_bins + 1)
    which = np.clip(np.digitize(wrapped, edges) - 1, 0, n_phase_bins - 1)
    wb = which[mask]
    bidx = breath_idx[mask]
    counts = np.zeros(n_phase_bins, dtype=int)
    for k in range(n_phase_bins):
        sel = wb == k
        counts[k] = np.unique(bidx[sel]).size if sel.any() else 0
    out = np.full((B, n_phase_bins), np.nan)
    for b in range(B):
        x = sosfiltfilt(sos_hp, mic_spec[:, b])[mask]
        for k in range(n_phase_bins):
            sel = wb == k
            if sel.any():
                out[b, k] = np.mean(x[sel])
    return out, edges, counts


# ---------------------------------------------------------------------------
# Cycle-quality mask (ported verbatim from resting_audit/rlib/mask.py)
#
# Two conditions: PERIODIC (inter-breath-interval within +-30% of the median,
# in runs of >=3 cycles) and SIMILAR SHAPE (each cycle correlates >=0.7 with a
# template = the median of the kept cycles' shapes). Excludes coughs/movement
# transients (like the ones seen polluting REM02006's breath-phase map) from
# any downstream feature that reads `mask`.
# ---------------------------------------------------------------------------

CYCLE_TOL = 0.30      # +-tolerance on IBI to call it "regular"
CYCLE_MIN_RUN = 3     # minimum consecutive regular cycles
CYCLE_CORR_THR = 0.70  # shape-correlation threshold against the template
CYCLE_WAVE_LEN = 32    # resample length used to compare cycle shape


def periodic_cycles(peaks, tol=CYCLE_TOL, min_run=CYCLE_MIN_RUN):
    """(start,end) sample pairs for cycles inside regular IBI runs; irregular
    ones are dropped."""
    if len(peaks) < min_run + 1:
        return []
    ibi = np.diff(peaks)
    med = np.median(ibi)
    reg = np.abs(ibi - med) <= tol * med
    out, i = [], 0
    while i < len(reg):
        if reg[i]:
            j = i
            while j < len(reg) and reg[j]:
                j += 1
            if j - i >= min_run:
                out += [(int(peaks[c]), int(peaks[c + 1])) for c in range(i, j)]
            i = j
        else:
            i += 1
    return out


def valid_cycles(ref_sig, fs, corr_thr=CYCLE_CORR_THR):
    """Cycles that are BOTH periodic (IBI) and shape-similar to the template.

    Returns (kept[(start,end)], sample_mask(bool), peaks, n_periodic).
    """
    phi, f_inst, sig_filt, peaks, fallback = respiratory_phase(ref_sig, fs)
    per = periodic_cycles(peaks)
    n = len(ref_sig)
    mask = np.zeros(n, bool)
    if len(per) < CYCLE_MIN_RUN:
        return [], mask, peaks, len(per)
    waves = []
    for (i, j) in per:
        seg = sig_filt[i:j]
        if len(seg) < 4:
            waves.append(None)
            continue
        x = np.linspace(0, 1, len(seg))
        xi = np.linspace(0, 1, CYCLE_WAVE_LEN)
        w = np.interp(xi, x, seg)
        w = (w - w.mean()) / (w.std() + 1e-9)
        waves.append(w)
    good = [w for w in waves if w is not None]
    if len(good) < CYCLE_MIN_RUN:
        return [], mask, peaks, len(per)
    tmpl = np.median(np.vstack(good), axis=0)
    tmpl = (tmpl - tmpl.mean()) / (tmpl.std() + 1e-9)
    kept = []
    for (i, j), w in zip(per, waves):
        if w is None:
            continue
        if np.corrcoef(w, tmpl)[0, 1] >= corr_thr:
            kept.append((i, j))
            mask[i:j] = True
    return kept, mask, peaks, len(per)


def build_cycle_mask(sig, fs, mode="none"):
    """(kept, sample_mask, peaks, n_periodic) for mode in {'valid_cycles',
    'periodic', 'none'}. 'none' = every sample True (today's default
    behavior in breath_phase_report — opt in to the others explicitly)."""
    if mode == "valid_cycles":
        return valid_cycles(sig, fs)
    phi, f_inst, sig_filt, peaks, fallback = respiratory_phase(sig, fs)
    n = len(sig)
    if mode == "periodic":
        kept = periodic_cycles(peaks)
    elif mode == "none":
        kept = [(int(peaks[i]), int(peaks[i + 1])) for i in range(len(peaks) - 1)]
    else:
        raise ValueError(f"unknown cycle_mask mode: {mode}")
    msk = np.zeros(n, bool)
    if mode == "none":
        msk[:] = True
    else:
        for (i, j) in kept:
            msk[i:j] = True
    return kept, msk, peaks, len(kept)


# ---------------------------------------------------------------------------
# Phase-locked lock-in (base + harmonics) — ported verbatim from
# Met_Rest_phaselocked.py. Feeds ffrac / PLV / Haralick below.
# ---------------------------------------------------------------------------

def phase_locked_lockin(mic_spec, phi, fs, cutoff_hz):
    """Demodulate every mic bin against the respiratory phase reference.

    mic_spec : (n, B) acoustic spectrogram (time x bins)
    phi      : (n,) instantaneous respiratory phase
    cutoff_hz: LPF cutoff in Hz (averaging bandwidth)

    Returns I_b, Q_b, R_b (B, n) and R_agg (n,) = L2 over bins.
    """
    n, B = mic_spec.shape
    nyq = fs / 2.0
    cos_ref = np.cos(phi)
    sin_ref = np.sin(phi)
    hp = min(0.02, nyq * 0.4)
    sos_hp = butter(2, hp / nyq, btype="high", output="sos")
    sos_lp = butter(4, min(0.99 * nyq, max(1e-3, cutoff_hz)) / nyq,
                    btype="low", output="sos")
    I_b = np.empty((B, n)); Q_b = np.empty((B, n)); R_b = np.empty((B, n))
    for b in range(B):
        x = sosfiltfilt(sos_hp, mic_spec[:, b])
        I_b[b] = sosfiltfilt(sos_lp, x * cos_ref)
        Q_b[b] = sosfiltfilt(sos_lp, x * sin_ref)
        R_b[b] = np.hypot(I_b[b], Q_b[b])
    return I_b, Q_b, R_b, np.linalg.norm(R_b, axis=0)


def harmonic_lockin(mic_spec, phi, fs, cutoff_hz, k):
    """Lock-in against the k-th harmonic of the respiratory phase. k=1
    reproduces phase_locked_lockin bin-by-bin. Returns I_b, Q_b, R_b (B, n)."""
    n, B = mic_spec.shape
    nyq = fs / 2.0
    cos_ref = np.cos(k * phi)
    sin_ref = np.sin(k * phi)
    hp = min(0.02, nyq * 0.4)
    sos_hp = butter(2, hp / nyq, btype="high", output="sos")
    sos_lp = butter(4, min(0.99 * nyq, max(1e-3, cutoff_hz)) / nyq,
                    btype="low", output="sos")
    I_b = np.empty((B, n)); Q_b = np.empty((B, n)); R_b = np.empty((B, n))
    for b in range(B):
        x = sosfiltfilt(sos_hp, mic_spec[:, b])
        I_b[b] = sosfiltfilt(sos_lp, x * cos_ref)
        Q_b[b] = sosfiltfilt(sos_lp, x * sin_ref)
        R_b[b] = np.hypot(I_b[b], Q_b[b])
    return I_b, Q_b, R_b


def _lockin_metrics(mic, sig, fs, cutoff):
    """Full lock-in for one 1-D respiratory reference + summary R_mean/PLV."""
    phi, f_inst, sig_filt, peaks, fallback = respiratory_phase(sig, fs)
    I_b, Q_b, R_b, R_agg = phase_locked_lockin(mic, phi, fs, cutoff)
    bR = R_b.mean(axis=1)
    dom = int(np.argmax(bR))
    th = np.arctan2(Q_b[dom], I_b[dom])
    w = R_b[dom]
    plv = float(np.abs(np.sum(w * np.exp(1j * th)) / (np.sum(w) + 1e-12)))
    return dict(phi=phi, f_inst=f_inst, sig_filt=sig_filt, peaks=peaks,
                fallback=fallback, I_b=I_b, Q_b=Q_b, R_b=R_b, R_agg=R_agg,
                R_mean=float(R_agg.mean()), plv=plv, dom=dom)


LOCKIN_CUTOFF = 0.05


# ---------------------------------------------------------------------------
# EXPERIMENTAL feature 1/3 — ffrac (flow fraction), Tier 1 CANDIDATE
#
# resting_audit/FINDINGS.md #1: ffrac_hi <-> FEV1% in COPD, partial r=-0.30
# (n=116, p_perm=0.002), CI95[-0.46,-0.11], survives adversarial verification
# (0/3 judges refute), robust across acoustic band / 4 respiratory references
# / data quality. THE validated candidate of the whole resting_audit — the
# only one that is.
# ---------------------------------------------------------------------------

def iq_features(mic0, sigref, mask, fs, cutoff=LOCKIN_CUTOFF):
    """Coherent I/Q phasor per band over `mask` samples. I = in-phase
    (mechanical/position), Q = quadrature (flow/sound); ffrac = |Q|/R isolates
    the flow fraction (scale-free). Returns flowamp_b*, ffrac_b*, composites."""
    phi, f_inst, sig_filt, peaks, fallback = respiratory_phase(sigref, fs)
    I_b, Q_b, R_b, R_agg = phase_locked_lockin(mic0, phi, fs, cutoff)
    n = min(I_b.shape[1], len(mask))
    mk = mask[:n]
    netI = I_b[:, :n][:, mk].mean(axis=1)
    netQ = Q_b[:, :n][:, mk].mean(axis=1)
    mech = np.abs(netI)
    flow = np.abs(netQ)
    R = np.sqrt(netI ** 2 + netQ ** 2)
    ffrac = flow / (R + 1e-12)
    dom = int(np.argmax(R))
    out = {}
    for b in range(mic0.shape[1]):
        out[f"flowamp_b{b}"] = float(flow[b])
        out[f"ffrac_b{b}"] = float(ffrac[b])
    B = mic0.shape[1]
    hi = slice(B // 2, B)
    lo = slice(0, max(1, B // 3))
    out.update({
        "flow_amp_hi": float(flow[hi].mean()), "mech_amp_hi": float(mech[hi].mean()),
        "flow_amp_lo": float(flow[lo].mean()), "mech_amp_lo": float(mech[lo].mean()),
        "ffrac_hi": float(ffrac[hi].mean()), "ffrac_lo": float(ffrac[lo].mean()),
        "ffrac_dom": float(ffrac[dom]), "flow_amp_dom": float(flow[dom]),
        "mech_amp_dom": float(mech[dom]),
        "flowR": float(np.sqrt((netQ ** 2).sum())),
        "mechR": float(np.sqrt((netI ** 2).sum())),
        "flow_over_mech": float(np.sqrt((netQ ** 2).sum())
                                / (np.sqrt((netI ** 2).sum()) + 1e-12))})
    return out


# ---------------------------------------------------------------------------
# EXPERIMENTAL feature 2/3 — PLV / coupling strength, DISCARDED as a severity
# marker
#
# resting_audit/FINDINGS.md #8: PLV/R/modidx <-> severity DISCARDED — dissolves
# within-COPD with the correct front-end (|partial|<=0.12, p>0.23); it was a
# composition artifact. Kept here as an EXPLORATORY diagnostic only (does it
# show acoustic-respiratory coupling exists at all), NOT as a validated
# severity/diagnostic signal.
# ---------------------------------------------------------------------------

def plv_features(mic0, sigref, mask, fs, cutoff=LOCKIN_CUTOFF):
    """Subset of resting_audit battery_features(): plv on the dominant bin +
    band-average PLV + its phase lag, restricted to `mask` samples."""
    phi, f_inst, sig_filt, peaks, fallback = respiratory_phase(sigref, fs)
    I_b, Q_b, R_b, R_agg = phase_locked_lockin(mic0, phi, fs, cutoff)
    n = min(R_agg.shape[0], len(mask))
    mk = mask[:n]
    band_R = R_b[:, :n][:, mk].mean(axis=1)
    dom = int(np.argmax(band_R))
    th = np.arctan2(Q_b[dom, :n], I_b[dom, :n])
    w = R_b[dom, :n]
    z = np.sum(w[mk] * np.exp(1j * th[mk])) / (np.sum(w[mk]) + 1e-12)
    plv_dom, theta_deg = float(np.abs(z)), float(np.degrees(np.angle(z)))
    B = mic0.shape[1]
    plv_bandavg = float(np.mean([
        np.abs(np.sum(R_b[b, :n][mk] * np.exp(1j * np.arctan2(Q_b[b, :n][mk], I_b[b, :n][mk])))
               / (np.sum(R_b[b, :n][mk]) + 1e-12)) for b in range(B)]))
    return {
        "plv": plv_dom,
        "plv_bandavg_mean": plv_bandavg,
        "theta_deg_mean": theta_deg,
        "dominant_bin": dom,
        "bin_concentration_mean": float(band_R.max() / (band_R.sum() + 1e-12)),
        "R_total_mean": float(R_agg[:n][mk].mean()),
        "R_total_cv": float(R_agg[:n][mk].std() / (R_agg[:n][mk].mean() + 1e-12)),
    }


# ---------------------------------------------------------------------------
# EXPERIMENTAL feature 3/3 — Haralick texture, FRAGILE (degraded to confound
# by adversarial verification)
#
# resting_audit/FINDINGS.md #7: harB <-> hyperinflation in Smoker, r=-0.45
# (n=54) passed the deterministic checklist but was DOWNGRADED to confound
# by the adversarial layer (2/3 judges refute: small-n optimism, sign flips
# in COPD/pooled, CI grazes zero, collinear). Needs replication. Included
# here as the most exploratory of the three — heaviest to compute, weakest
# evidence.
# ---------------------------------------------------------------------------

NPH = 16          # phase bins per cycle footprint
NLEVELS = 8       # gray levels for quantization
MIRROR = 2        # mirror-tiling repeats (mahotas needs a decent-size image)
HAR_NAMES = ["asm", "contrast", "correlation", "variance", "idm", "sum_avg",
             "sum_var", "sum_ent", "entropy", "diff_var", "diff_ent", "imc1", "imc2"]


def _recon_band(mic, ref_sig, fs, cutoff, b):
    """Raw highpassed series + K*-harmonic reconstruction of band b, K* picked
    by how much each harmonic still stands above the high-order noise floor
    (ported from quality_viewer._recon_band)."""
    n = min(len(mic), len(ref_sig))
    mic, ref_sig = mic[:n], ref_sig[:n]
    phi, f_inst, sig_filt, peaks, fallback = respiratory_phase(ref_sig, fs)
    Kmax = min(8, max(2, int(0.8 * (fs / 2.0) / (max(np.median(f_inst), 0.1)))))
    xa = sig_filt - np.mean(sig_filt)
    A = np.array([np.abs(np.mean(xa * np.exp(-1j * k * phi))) for k in range(1, Kmax + 1)])
    rel = A / (A[0] + 1e-12)
    floor = float(np.median(rel[-3:])) if Kmax >= 4 else 0.0
    thr = max(0.10, 3.0 * floor)
    Kstar = 1
    for k in range(2, Kmax + 1):
        if rel[k - 1] >= thr:
            Kstar = k
        else:
            break
    recon = np.zeros(n)
    for k in range(1, Kstar + 1):
        Ik, Qk, _ = harmonic_lockin(mic, phi, fs, cutoff, k)
        recon += Ik[b] * np.cos(k * phi) + Qk[b] * np.sin(k * phi)
    nyq = fs / 2.0
    sos_hp = butter(2, min(0.02, nyq * 0.4) / nyq, btype="high", output="sos")
    raw_hp = sosfiltfilt(sos_hp, mic[:, b])
    return raw_hp, recon, Kstar


def _recon_spectrogram(mic, ref, fs, cutoff=LOCKIN_CUTOFF):
    n = min(len(mic), len(ref))
    B = mic.shape[1]
    recon = np.empty((n, B))
    for b in range(B):
        _, rec_b, _ = _recon_band(mic, ref, fs, cutoff, b)
        recon[:, b] = rec_b[:n]
    return recon, n


def _footprint(spec, ini, fin, nph=NPH):
    seg = spec[ini:fin]
    if len(seg) < 4:
        return None
    x = np.linspace(0, 1, len(seg))
    xi = np.linspace(0, 1, nph)
    return np.stack([np.interp(xi, x, seg[:, b]) for b in range(seg.shape[1])])


def _quantize(fp, levels=NLEVELS):
    z = (fp - fp.mean(axis=1, keepdims=True)) / (fp.std(axis=1, keepdims=True) + 1e-9)
    edges = np.quantile(z, np.linspace(0, 1, levels + 1))
    q = np.clip(np.searchsorted(edges[1:-1], z.ravel()), 0, levels - 1).astype(np.uint8)
    q = q.reshape(z.shape)
    return None if q.min() == q.max() else q


def _mirror_tile(img, reps=MIRROR):
    out = img
    for _ in range(reps):
        top = np.hstack([out, np.fliplr(out)])
        out = np.vstack([top, np.flipud(top)])
    return out


def _haralick_vec(img):
    import mahotas.features as mf
    try:
        return mf.haralick(img, return_mean=True, ignore_zeros=False)
    except Exception:
        return None


def haralick_features(mic, ref, fs, cycles, cutoff=LOCKIN_CUTOFF):
    """Mean/std Haralick texture (13 metrics x raw + reconstructed) over
    `cycles` (start,end) pairs, e.g. from valid_cycles(). Returns None if
    fewer than CYCLE_MIN_RUN cycles survive footprinting/quantization."""
    if len(cycles) < CYCLE_MIN_RUN:
        return None
    recon, n = _recon_spectrogram(mic, ref, fs, cutoff)
    micn = mic[:n]
    HA, HB, coh_fp = [], [], []
    for ini, fin in cycles:
        if fin > n:
            continue
        fa, fb = _footprint(micn, ini, fin), _footprint(recon, ini, fin)
        if fa is None or fb is None:
            continue
        qa, qb = _quantize(fa), _quantize(fb)
        if qa is None or qb is None:
            continue
        va, vb = _haralick_vec(_mirror_tile(qa)), _haralick_vec(_mirror_tile(qb))
        if va is None or vb is None:
            continue
        HA.append(va)
        HB.append(vb)
        za = ((fa - fa.mean()) / (fa.std() + 1e-9)).ravel()
        zb = ((fb - fb.mean()) / (fb.std() + 1e-9)).ravel()
        coh_fp.append(float(np.corrcoef(za, zb)[0, 1]))
    if len(HA) < CYCLE_MIN_RUN:
        return None
    HA, HB = np.array(HA), np.array(HB)
    out = {"n_cycles": int(len(HA))}
    for i, nm in enumerate(HAR_NAMES):
        out[f"harA_{nm}_mean"] = float(np.mean(HA[:, i]))
        out[f"harA_{nm}_std"] = float(np.std(HA[:, i]))
        out[f"harB_{nm}_mean"] = float(np.mean(HB[:, i]))
        out[f"harB_{nm}_std"] = float(np.std(HB[:, i]))
    cf = np.array(coh_fp)
    cf = cf[np.isfinite(cf)]
    out["coh_footprint_mean"] = float(np.mean(cf)) if len(cf) else float("nan")
    out["coh_footprint_std"] = float(np.std(cf)) if len(cf) else float("nan")
    return out


# ---------------------------------------------------------------------------
# Hampel filter — outlier-only correction for a 1-D series (e.g. per-breath
# rate). Unlike a rolling median/mean, it leaves every NON-outlier point
# exactly as measured; only points that deviate from their local neighborhood
# by more than `n_sigmas` robust-scaled MADs get replaced by the local
# median. Preserves real, sustained trend changes at full fidelity while
# still resisting a single spurious breath (cough, sigh, movement artifact).
# ---------------------------------------------------------------------------

def hampel_filter(x, window=5, n_sigmas=3.0):
    """(filtered, is_outlier) for 1-D array x.

    window    : neighborhood size (centered; shrinks at the array edges)
    n_sigmas  : how many robust-scaled MADs a point must deviate by the
                local median to be flagged/replaced
    """
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    out = x.copy()
    is_outlier = np.zeros(n, dtype=bool)
    k = 1.4826  # scales MAD to be a consistent estimator of std for Gaussian data
    half = window // 2
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i + half + 1)
        neighborhood = x[lo:hi]
        med = np.median(neighborhood)
        mad = k * np.median(np.abs(neighborhood - med))
        if mad < 1e-9:
            continue
        if abs(x[i] - med) > n_sigmas * mad:
            out[i] = med
            is_outlier[i] = True
    return out, is_outlier


def synth_recording(fs=10.0, snr_db=8.0, seed=0, duration_s=120, bpm=15.0):
    """Synthetic accel+mic recording for a dependency-free smoke test."""
    rng = np.random.default_rng(seed)
    n = int(duration_s * fs)
    t = np.arange(n) / fs
    inst = (bpm / 60.0) * (1 + 0.05 * np.sin(2 * np.pi * 0.03 * t))
    phi = np.cumsum(2 * np.pi * inst / fs)
    chest = np.sin(phi)
    acc = np.column_stack([0.02 * rng.standard_normal(n),
                           0.02 * rng.standard_normal(n),
                           chest + 0.05 * rng.standard_normal(n)])
    B = 10
    lag = np.deg2rad(70)
    mod = np.cos(phi - lag)
    mic = rng.normal(0, 0.1, (n, B))
    for b in [5, 6, 7]:
        mic[:, b] += mod * (0.8 + 0.2 * rng.random())
    pw = np.mean(mod ** 2)
    mic += rng.normal(0, np.sqrt(pw / 10 ** (snr_db / 10)), (n, B))
    return acc, mic, fs