from scipy.signal import find_peaks
import numpy as np

def get_fvc_segment(signal, fs, min_distance_sec=2, min_std_prc=0.8):
    
    distance = int(min_distance_sec * fs)
    peaks, _ = find_peaks(signal, distance=distance, prominence=np.std(signal) * min_std_prc)
    if len(peaks) < 2:
        print("Aviso: Pocos picos detectados, usando máximos globales.")
        return sorted(np.argsort(signal)[-2:])
    heights = signal[peaks]
    top_2_idx = np.argsort(heights)[-2:]
    selected_peaks = peaks[top_2_idx]
    first_sample, second_sample = np.sort(selected_peaks)

    return int(first_sample), int(second_sample)