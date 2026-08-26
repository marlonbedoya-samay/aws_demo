import numpy as np
import matplotlib.pyplot as plt
from .review_measurement_quality import review_measurement_quality
from .get_fvc_segment import get_fvc_segment
from .filters import apply_sos_filter
from .projections import apply_optimum_projection
from .exponential_fades import exponential_fade_in, exponential_fade_out
from .synced_moving_functions import synced_moving_dynamic_range, synced_moving_variance
from .apply_savgol_smooth import apply_savgol_smooth


class FVCSegmentTooShortError(Exception):
    """Raised when the detected FVC segment is shorter than the clinical
    minimum (6s) — see specs/2026-08-26-calidad-segmentador/requirements.md."""
    pass


def get_fvc_segment_from_acc(
    normalized_acc, 
    fs, 
    low_cutoff=0.01, 
    high_cutoff=3.0, 
    fade_duration=5.0,
    savgol_win=11,
    savgol_poly=3,
    mov_win=10,
    mov_overlap=9,
    min_dist_sec=4.0,
    min_std_prc=0.8,
    expand_secs=None,
    search_start_sec=30.0,
    plot=False,
    verbose=False
):
    """
    Extracts the Forced Vital Capacity (FVC) segment from raw accelerometer data.

    This function filters the signal, estimates gravity to perform a stabilized 
    horizontal projection, and identifies the start and end of the FVC maneuver 
    using moving variance and dynamic range peaks.

    Args:
        normalized_acc (np.ndarray): Nx3 array of normalized acceleration (g).
        fs (int): Sampling frequency in Hz.
        low_cutoff (float): High-pass filter cutoff to remove DC/Gravity offset.
        high_cutoff (float): Low-pass filter cutoff to remove high-frequency noise.
        fade_duration (float): Duration in seconds for exponential fade in/out.
        savgol_win (int): Window size for Savitzky-Golay smoothing (must be odd).
        savgol_poly (int): Polynomial order for Savitzky-Golay smoothing.
        mov_win (int): Window size (samples) for moving variance/dynamic range.
        mov_overlap (int): Overlap (samples) for moving variance/dynamic range.
        min_dist_sec (float): Minimum distance in seconds between detected FVC peaks.
        min_std_prc (float): Height threshold for peak detection (0.0 to 1.0).
        expand_secs (float, optional): Seconds to expand the segment at both ends.
        search_start_sec (float): Seconds to skip at the start of the recording
            before searching for FVC peaks (assumed normal-breathing window).
            Does not affect the quality review (step 3) nor the returned z_pure
            signal — only the peak search in step 7.
        plot (bool): If True, generates a diagnostic plot of the segmentation.
        verbose (bool): If True, prints status and quality metrics to console.

    Returns:
        tuple: (peak1, peak2, quality_info)
            peak1 (int): Start index of the FVC segment.
            peak2 (int): End index of the FVC segment.
            z_pure (ndarray): Projected acc signal.
            quality_info (list): [is_optimal, stats, min_entropy_axis].
    """
    
    # 1. Band-pass filtering to isolate dynamic breathing component
    acc_filtered = apply_sos_filter(normalized_acc, fs=fs, btype='high', cutoff=low_cutoff)
    acc_filtered = apply_sos_filter(acc_filtered, fs=fs, btype='low', cutoff=high_cutoff)
    
    # 2. Gravity estimation (DC component)
    g_est = normalized_acc - acc_filtered

    # 3. Quality Review & Axis Selection
    is_optimal, stats, min_entropy_axis = review_measurement_quality(
        normalized_acc, fs, verbose=verbose
    )

    if not is_optimal and verbose:
        print("Measurement rejected. Quality metrics below threshold.")

    # 4. Stabilized Projection
    # Project onto the axis with the cleanest signal (lowest spectral entropy)
    z_pure = apply_optimum_projection(acc_filtered, g_est, component=min_entropy_axis)

    # 5. Signal Conditioning (Fades & Smoothing)
    fade_in = exponential_fade_in(duration_sec=fade_duration, sample_rate=fs)
    fade_out = exponential_fade_out(duration_sec=fade_duration, sample_rate=fs)
    
    z_pure[:len(fade_in)] *= fade_in
    z_pure[-len(fade_out):] *= fade_out

    z_pure = apply_savgol_smooth(z_pure, window_size=savgol_win, polyorder=savgol_poly)

    ######
    slope_signal = np.concatenate((np.diff(z_pure), [0]))
    slope_signal[slope_signal < 0] = 0
    slope_signal /= np.max(slope_signal)
    ######

    # 6. Feature Extraction for Segmentation
    moving_variance = synced_moving_variance(z_pure, window_size=mov_win, overlap=mov_overlap)
    moving_dynamic_range = synced_moving_dynamic_range(z_pure, window_size=mov_win, overlap=mov_overlap)

    ######
    moving_variance *= slope_signal
    moving_dynamic_range *= slope_signal
    ######

    # 7. Segment Detection
    # Detect boundaries using both variance and dynamic range to increase robustness.
    # Skip the first `search_start_sec` seconds (assumed normal breathing, not the
    # FVC maneuver) before searching for peaks; shift indices back afterwards so
    # peak1/peak2 stay absolute over the full-length signal.
    search_start_offset = int(search_start_sec * fs)

    p1_var, p2_var = get_fvc_segment(
        moving_variance[search_start_offset:], fs=fs, min_distance_sec=min_dist_sec, min_std_prc=min_std_prc
    )
    p1_dr, p2_dr = get_fvc_segment(
        moving_dynamic_range[search_start_offset:], fs=fs, min_distance_sec=min_dist_sec, min_std_prc=min_std_prc
    )

    p1_var += search_start_offset
    p2_var += search_start_offset
    p1_dr += search_start_offset
    p2_dr += search_start_offset

    # Combine results: take the most inclusive boundaries
    peak1 = min(p1_var, p1_dr)
    peak2 = max(p2_var, p2_dr)

    # Minimum segment duration gate (clinical requirement, no upper cap)
    if (peak2 - peak1) / fs < 6.0:
        raise FVCSegmentTooShortError(
            f"segmento FVC de {(peak2 - peak1) / fs:.1f}s, menor al minimo de 6s"
        )

    # 8. Boundary Expansion
    if expand_secs:
        expand_samples = int(expand_secs * fs)
        peak1 = max(0, peak1 - expand_samples)
        peak2 = min(len(z_pure), peak2 + expand_samples)

    # 9. Visualization
    if plot:
        _plot_fvc_results(
            z_pure, moving_variance, moving_dynamic_range, 
            peak1, peak2, p1_var, p2_var, p1_dr, p2_dr, fs
        )

    return peak1, peak2, z_pure, [is_optimal, stats, min_entropy_axis]


def _plot_fvc_results(z_pure, mov_var, mov_dr, p1, p2, p1_v, p2_v, p1_d, p2_d, fs):
    """Internal helper to handle plotting logic."""
    fig, ax = plt.subplots(3, 1, figsize=(12, 10), sharex=True)
    time = np.arange(len(z_pure)) / fs

    # Raw Pure Z
    ax[0].plot(time, z_pure, color='#34495e', lw=1, label='Stabilized Acc')
    ax[0].axvspan(p1/fs, p2/fs, color='green', alpha=0.15, label='Final FVC Segment')
    ax[0].set_ylabel('Acc (g)')
    ax[0].set_title('Forced Vital Capacity - Acceleration Analysis', fontsize=14)
    ax[0].legend(loc='upper right')
    ax[0].grid(True, alpha=0.3)

    # Variance
    ax[1].plot(time, mov_var, color='#e67e22', lw=1.5, label='Moving Variance')
    ax[1].scatter([p1_v/fs, p2_v/fs], [mov_var[p1_v], mov_var[p2_v]], color='red', zorder=5)
    ax[1].set_ylabel('Variance')
    ax[1].legend(loc='upper right')
    ax[1].grid(True, alpha=0.3)

    # Dynamic Range
    ax[2].plot(time, mov_dr, color='#2980b9', lw=1.5, label='Moving Dynamic Range')
    ax[2].scatter([p1_d/fs, p2_d/fs], [mov_dr[p1_d], mov_dr[p2_d]], color='red', zorder=5)
    ax[2].set_ylabel('Range (Max-Min)')
    ax[2].set_xlabel('Time (seconds)')
    ax[2].legend(loc='upper right')
    ax[2].grid(True, alpha=0.3)

    fig.tight_layout()
    plt.show()