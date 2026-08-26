import numpy as np

def synced_moving_variance(signal, window_size, overlap):

    step = window_size - overlap
    indices = np.arange(0, len(signal) - window_size + 1, step)
    variances = [np.var(signal[i : i + window_size]) for i in indices]
    window_centers = indices + (window_size - 1) / 2
    original_indices = np.arange(len(signal))
    synced_variance = np.interp(original_indices, window_centers, variances)
    
    return synced_variance

def synced_moving_dynamic_range(signal, window_size, overlap):

    step = window_size - overlap
    indices = np.arange(0, len(signal) - window_size + 1, step)
    dynamic_ranges = [np.ptp(signal[i : i + window_size]) for i in indices]
    window_centers = indices + (window_size - 1) / 2
    original_indices = np.arange(len(signal))
    synced_dr = np.interp(original_indices, window_centers, dynamic_ranges)
    
    return synced_dr