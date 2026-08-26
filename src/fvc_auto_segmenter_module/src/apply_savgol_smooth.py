import numpy as np
from scipy.signal import savgol_filter

def apply_savgol_smooth(data, window_size=11, polyorder=3, axis=0):
    """
    Applies the Savitzky-Golay smoothing filter to the signal.
    
    Parameters:
    -----------
    data        : np.ndarray - Input signal (1D or ND).
    window_size : int   - The length of the filter window (must be an odd integer).
    polyorder   : int   - The order of the polynomial used to fit the samples 
                          (must be less than window_size).
    axis        : int   - The axis of the array to which the filter is applied.
    """
    # Safety check: window_size must be odd
    if window_size % 2 == 0:
        window_size += 1
        
    smoothed_signal = savgol_filter(data, 
                                    window_length=window_size, 
                                    polyorder=polyorder, 
                                    axis=axis,
                                    mode='interp')
    
    return smoothed_signal