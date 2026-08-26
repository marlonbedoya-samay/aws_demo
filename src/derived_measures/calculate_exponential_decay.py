import numpy as np
from .robust_range import robust_range
from scipy.optimize import curve_fit
from scipy.ndimage import uniform_filter1d

def calculate_exponential_decay(signal: np.ndarray, k: int = 5, window_size: int = 25) -> tuple[float, float]:
    """
    Fits a 1D signal to an exponential decay model of the form:

        f(t) = A * exp(-t / tau) + B

    and returns the estimated decay constant (tau) and the number of zero crossings 
    in the residual (difference between the original signal and the fitted curve).

    Parameters
    ----------
    signal : np.ndarray
        A 1D NumPy array representing the signal to be fitted.

    k : int, optional
        Number of extreme values used to compute the robust amplitude estimate (A) 
        using the `robust_range` function. Must be an odd number. Default is 5.

    window_size : int, optional
        Window size used for moving average smoothing to estimate the baseline offset (B) 
        more robustly by reducing the influence of noise and outliers. Default is 25.

    Returns
    -------
    tau : float
        Estimated time constant of the exponential decay. Returns np.nan if the fit fails 
        or the signal is too short.

    zero_crossings : int
        Number of zero crossings in the residual between the actual signal and the fitted 
        exponential curve. This provides a simple estimate of signal fluctuations or noise 
        relative to the fitted model.
    """

    def exp_decay(t, A, tau, B):
        return A * np.exp(-t / tau) + B

    if len(signal) <= 10:
        return np.nan, np.nan

    t = np.arange(len(signal))

    try:
        # Use robust_range to estimate A (amplitude) in a way resistant to outliers.
        A_est = robust_range(signal, k=k)
        smoothed_signal = uniform_filter1d(signal, size=window_size)
        B_est = np.min(smoothed_signal)
        tau_est = len(signal) / 3

        popt, _ = curve_fit(
            exp_decay,
            t,
            signal,
            p0=[A_est, tau_est, B_est],
            bounds=([0, 0, -np.inf], [np.inf, np.inf, np.inf]),
            # Increase the maximum number of evaluations if needed.
            maxfev=2000
        )
        fitted = exp_decay(t, *popt)
        tau = popt[1]

        residual = signal - fitted
        zero_crossings = np.sum(np.diff(np.signbit(residual)))

        return float(tau), float(zero_crossings)

    except Exception:
        return np.nan, np.nan