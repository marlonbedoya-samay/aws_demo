import numpy as np

def detrend_acoustic_bands(matrix):
    # detrend
    matrix_t = np.transpose(matrix)
    detrended = matrix_t.copy()
    for band in range(matrix.shape[1]):
                detrended[band] = adapt_threshold(matrix_t[band])
    detrended  = np.transpose(detrended)
    return detrended

def adapt_threshold(data_points):
    # Calculate the first and third quartiles (Q1 and Q3)
    q1 = np.percentile(data_points, 25)
    q3 = np.percentile(data_points, 75)

    # Calculate the interquartile range (IQR)
    iqr = q3 - q1

    # Define a threshold (you can adjust this value based on your needs)
    threshold = 1.5  # A common value is 1.5, but you can adjust it

    # Identify overpeaks
    overpeaks = [index for index,x in enumerate(data_points) if x > q3 + threshold * iqr or x < q1 - threshold * iqr]
    acum = 0
    for index, value in enumerate(data_points):
        if index not in overpeaks:
            acum += value
    mean_ = acum/(len(data_points)-len(overpeaks))
    detrended = data_points-[mean_]*len(data_points)
    return detrended