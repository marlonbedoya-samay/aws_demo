import numpy as np

def robust_range(signal: np.ndarray, k: int = 5) -> float:
    """
    Computes the robust range of a signal using the medians of the k largest 
    and k smallest values.

    The robust range is a dispersion measure that is resistant to outliers. 
    It is calculated as the difference between the median of the top k values 
    and the median of the bottom k values of the signal.

    Parameters
    ----------
    signal : np.ndarray
        A NumPy array of any dimension containing the signal values to analyze.
    k : int, optional
        Number of extreme values to consider at each end of the distribution.
        Must be an odd number. Default is 5.

    Returns
    -------
    float
        The difference between the median of the k largest values and the median 
        of the k smallest values.
    """

    if k % 2 == 0:
        raise ValueError("k must be an odd number")

    flat = np.sort(signal.ravel())
    if len(flat) < k:
        raise ValueError("The signal has fewer elements than k")

    maxk = flat[-k:]
    mink = flat[:k]

    output = {
        "RobustRangeV0": float(np.median(maxk) - np.median(mink))
    }

    return output