import numpy as np
import librosa

def dtw_distance(signal1: np.ndarray, signal2: np.ndarray, window=None) -> float:
    """
    Computes the DTW (Dynamic Time Warping) distance between two signals
    using librosa.sequence.dtw.

    Parameters
    ----------
    signal1 : array-like
        First 1D signal vector.
    signal2 : array-like
        Second 1D signal vector. Must have length ≥ 1.
    window : int or None, optional
        Sakoe-Chiba window size. If None, no constraint is applied;
        otherwise, defines the maximum allowed deviation for alignment.

    Returns
    -------
    float
        Minimum accumulated DTW distance between signal1 and signal2.
    """
    # Convert inputs to NumPy arrays
    s1 = np.asarray(signal1, dtype=float)
    s2 = np.asarray(signal2, dtype=float)

    # Create the cost matrix (absolute distance)
    # The cost for each pair (i, j) is |s1[i] - s2[j]|.
    cost_matrix = np.abs(s1[:, None] - s2[None, :])

    # Call librosa.sequence.dtw
    # If 'window' is provided, use it to limit the Sakoe-Chiba band.
    if window is not None:
        # librosa.sequence.dtw expects 'band_rad' as the window radius
        D, wp = librosa.sequence.dtw(C=cost_matrix, band_rad=window)
    else:
        # No window constraint
        D, wp = librosa.sequence.dtw(C=cost_matrix)

    # The minimum accumulated DTW distance is in the bottom-right corner of D
    distance = D[-1, -1]

    output = {
        "DTWDistanceV0": float(distance)
    }

    return output