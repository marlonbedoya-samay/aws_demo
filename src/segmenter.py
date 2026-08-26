import numpy as np

def segmenter(acoustic_matrix: np.ndarray, fs: int, splits: dict) -> dict:

    segmented_data = {}
    try:
        for name, bounds in splits.items():
            start, end = bounds
            segmented_data[name] = acoustic_matrix[start:end, :]

        return segmented_data
    except Exception as e:
        print('[SEGMENTER] Error while segmenting acoustic matrix.')
        print(e)
        return {}