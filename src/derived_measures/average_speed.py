import numpy as np

def average_speed(signal: np.ndarray, fs: int = 10) -> float:
    """
    Calculates the average speed of a time-series signal.

    The average speed is a measure of the variability or volatility of a signal,
    computed as the mean of the absolute differences between consecutive values.
    It is useful for characterizing how quickly a signal changes over time.

    The algorithm follows these steps:
      1) Differentiate the signal
      2) Take the absolute value of the result
      3) Compute the average (excluding NaN values)

    Parameters
    ----------
    signal : np.ndarray
        One-dimensional NumPy array containing the time-series signal values.
        It is assumed that the values are ordered chronologically.

    fs : int, optional
        Sampling frequency of the signal in Hz. Default is 10.

    Returns
    -------
    float
        The average of the absolute differences between consecutive signal values.
    """
    # Differentiate signal
    dt = 1 / fs
    diff = np.diff(signal, 1) / dt

    # Take absolute value
    abs_diff = np.abs(diff)

    # Compute mean excluding NaN
    avg_speed = np.nanmean(abs_diff)

    output = {
        "AverageSpeedV0": avg_speed
    }

    return output