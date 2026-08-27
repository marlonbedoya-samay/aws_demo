import numpy as np
import matplotlib.pyplot as plt
from .review_measurement_quality import review_measurement_quality
from .get_fvc_segment import get_fvc_segment
from .filters import apply_sos_filter
from .projections import apply_optimum_projection
from .exponential_fades import exponential_fade_in, exponential_fade_out
from .synced_moving_functions import synced_moving_dynamic_range, synced_moving_variance
from .apply_savgol_smooth import apply_savgol_smooth
from .spectral_entropy import spectral_entropy

def acc_perpendicular_projection(
    normalized_acc, 
    fs, 
    low_cutoff=0.08, 
    high_cutoff=3.0, 
    fade_duration=5.0,
    savgol_win=11,
    savgol_poly=3,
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

    # 3. Axis Selection (lowest spectral entropy)
    entropies = [
        spectral_entropy(normalized_acc[:, i], fs, method='welch')
        for i in range(normalized_acc.shape[1])
    ]
    min_entropy_axis = np.argmin(entropies)

    if verbose:
        print(f"Spectral Entropy -> X: {entropies[0]:.3f} | Y: {entropies[1]:.3f} | Z: {entropies[2]:.3f}")

    # 4. Stabilized Projection
    # Project onto the axis with the cleanest signal (lowest spectral entropy)
    z_pure = apply_optimum_projection(acc_filtered, g_est, component=min_entropy_axis)

    # # 5. Signal Conditioning (Fades & Smoothing)
    # fade_in = exponential_fade_in(duration_sec=fade_duration, sample_rate=fs)
    # fade_out = exponential_fade_out(duration_sec=fade_duration, sample_rate=fs)
    
    # z_pure[:len(fade_in)] *= fade_in
    # z_pure[-len(fade_out):] *= fade_out

    z_pure = apply_savgol_smooth(z_pure, window_size=savgol_win, polyorder=savgol_poly)

    return z_pure