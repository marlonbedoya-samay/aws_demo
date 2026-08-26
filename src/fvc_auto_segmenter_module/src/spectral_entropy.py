import numpy as np
from scipy.signal import welch, periodogram

def spectral_entropy(x, fs, method='welch', nperseg=256):

    if method == 'welch':
        _, psd = welch(x, fs, nperseg=nperseg)
    elif method == 'fft':
        _, psd = periodogram(x, fs)
    else:
        raise ValueError("Method must be 'welch' or 'fft'")

    psd_norm = psd / np.sum(psd)
    non_zero_psd = psd_norm[psd_norm > 0]
    se = -np.sum(non_zero_psd * np.log2(non_zero_psd))
    se_normalized = se / np.log2(len(psd_norm))
    
    return se_normalized