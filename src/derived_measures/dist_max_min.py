import numpy as np

def dist_max_min(
    signal: np.ndarray,
    fps: float = 10,
    cycle_duration: float = 6.0,
    k: int = 5
) -> float:
    """
    Normalized distance between the robust maximum (median of the top k values)
    and the robust minimum (median of the bottom k values) in a 1D signal.

    Parameters
    ----------
    signal : np.ndarray, shape (n_frames,)
        Time series of values.
    fps : float
        Frames per second (sampling rate).
    cycle_duration : float, optional (default is 6.0)
        Duration of a full cycle in seconds.
    k : int
        Number of maximum and minimum values to consider for robust estimation.

    Returns
    -------
    float
        Normalized distance in the range [0, 1], where 1 corresponds to 
        half the cycle duration.
    """
    # 1) Extract top-k and bottom-k values
    if signal.size < k:
        raise ValueError("Signal must have at least k samples.")

    # Indices of the k largest and smallest values
    topk_idx = np.argpartition(signal, -k)[-k:]
    botk_idx = np.argpartition(signal, k)[:k]

    # Median values
    med_max_val = np.median(signal[topk_idx])
    med_min_val = np.median(signal[botk_idx])

    # First frame (index) where each median occurs
    # max_frame = np.min(np.where(signal == med_max_val)[0])
    # min_frame = np.min(np.where(signal == med_min_val)[0])
    max_frame = topk_idx[np.argmin(np.abs(signal[topk_idx] - med_max_val))]
    min_frame = botk_idx[np.argmin(np.abs(signal[botk_idx] - med_min_val))]    

    # 2) Distance in frames, accounting for wrap-around
    raw_dist = abs(int(max_frame) - int(min_frame))
    half_cycle_f = fps * (cycle_duration / 2.0)
    full_cycle_f = fps * cycle_duration

    if raw_dist > half_cycle_f:
        dist_frames = full_cycle_f - raw_dist
    else:
        dist_frames = raw_dist

    # 3) Normalize: seconds / (half cycle duration)
    dist_seconds = dist_frames / fps
    dist_norm = dist_seconds / (cycle_duration / 2.0)

    output = {
        "DistMaxMinV0": dist_norm
    }

    return output