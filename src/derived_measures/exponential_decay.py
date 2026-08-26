import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.optimize import curve_fit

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

    return float(np.median(maxk) - np.median(mink))

def exponential_decay(signal: np.ndarray, k: int = 5, window_size: int = 25) -> dict:
    """
    Fits a 1D signal to an exponential decay model of the form:
        f(t) = A * exp(-t / tau) + B
    
    where:
    - A > 0: amplitude of decay (signal starts at A+B, decays towards B)
    - tau > 0: time constant
    - B: baseline offset
    """
    
    def exp_decay(t, A, tau, B):
        return A * np.exp(-t / tau) + B

    if len(signal) <= 10:
        return {'Tau': np.nan, 'ZeroCrossings': np.nan}

    t = np.arange(len(signal))

    try:
        # Robust amplitude estimation
        A_est = robust_range(signal, k=k)
        
        # Baseline estimation using smoothed minimum
        smoothed_signal = uniform_filter1d(signal, size=window_size)
        B_est = np.min(smoothed_signal)
        
        # Initial tau estimate (heuristic: ~1/3 of signal length)
        tau_est = (0.1 + 3)/2
        
        # CORRECTED BOUNDS:
        # A: [eps, inf)  - strictly positive amplitude
        # tau: [0.1, inf) - strictly positive time constant (avoid div/0)
        # B: [-inf, inf]  - baseline can be negative
        popt, _ = curve_fit(
            exp_decay,
            t,
            signal,
            p0=[A_est, tau_est, B_est],
            bounds=(
                [-np.inf, 0.1, -np.inf],  # Lower bounds: [A_min, tau_min, B_min]
                [np.inf, 3, np.inf]       # Upper bounds: [A_max, tau_max, B_max]           
            ),
            maxfev=5000  # Incrementado para mayor robustez
        )
        
        fitted = exp_decay(t, *popt)
        tau = popt[1]

        residual = signal - fitted
        zero_crossings = np.sum(np.diff(np.signbit(residual)))

        # return float(tau), int(zero_crossings)
        return {'Tau': float(tau), 'ZeroCrossings': int(zero_crossings)}

    except Exception as e:
        print(f"Fit failed: {e}")
        # return np.nan, np.nan
        return {'Tau': np.nan, 'ZeroCrossings': np.nan}


#####################################################
####### Original implementation for reference #######
#####################################################

# def exponential_decay(signal: np.ndarray, k: int = 5, window_size: int = 25) -> tuple[float, float]:
#     """
#     Fits a 1D signal to an exponential decay model of the form:

#         f(t) = A * exp(-t / tau) + B

#     and returns the estimated decay constant (tau) and the number of zero crossings 
#     in the residual (difference between the original signal and the fitted curve).

#     Parameters
#     ----------
#     signal : np.ndarray
#         A 1D NumPy array representing the signal to be fitted.

#     k : int, optional
#         Number of extreme values used to compute the robust amplitude estimate (A) 
#         using the `robust_range` function. Must be an odd number. Default is 5.

#     window_size : int, optional
#         Window size used for moving average smoothing to estimate the baseline offset (B) 
#         more robustly by reducing the influence of noise and outliers. Default is 25.

#     Returns
#     -------
#     tau : float
#         Estimated time constant of the exponential decay. Returns np.nan if the fit fails 
#         or the signal is too short.

#     zero_crossings : int
#         Number of zero crossings in the residual between the actual signal and the fitted 
#         exponential curve. This provides a simple estimate of signal fluctuations or noise 
#         relative to the fitted model.
#     """

#     def exp_decay(t, A, tau, B):
#         return A * np.exp(-t / tau) + B

#     if len(signal) <= 10:
#         return np.nan, np.nan

#     t = np.arange(len(signal))

#     try:
#         # Use robust_range to estimate A (amplitude) in a way resistant to outliers.
#         A_est = robust_range(signal, k=k)
#         smoothed_signal = uniform_filter1d(signal, size=window_size)
#         B_est = np.min(smoothed_signal)
#         tau_est = len(signal) / 3

#         popt, _ = curve_fit(
#             exp_decay,
#             t,
#             signal,
#             p0=[A_est, tau_est, B_est],
#             bounds=([0, 0, -np.inf], [np.inf, np.inf, np.inf]),
#             # Increase the maximum number of evaluations if needed.
#             maxfev=2000
#         )
#         fitted = exp_decay(t, *popt)
#         tau = popt[1]

#         residual = signal - fitted
#         zero_crossings = np.sum(np.diff(np.signbit(residual)))

#         return float(tau), float(zero_crossings)

#     except Exception:
#         return np.nan, np.nan