from scipy.signal import butter, sosfiltfilt

def apply_sos_filter(data, fs, cutoff, btype='low', order=3):
    """
    Applies a Butterworth filter using Second-Order Sections (SOS).
    
    Parameters:
    - data: The input signal.
    - fs: Sampling frequency (Hz).
    - cutoff: Single value (float) for low/high, or [low, high] for bandpass.
    - btype: 'low', 'high', or 'bandpass'.
    - order: The order of the filter.
    """

    sos = butter(order, cutoff, btype=btype, fs=fs, output='sos')
    return sosfiltfilt(sos, data, axis=0)