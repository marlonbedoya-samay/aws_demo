import numpy as np

def exponential_fade_in(duration_sec, sample_rate=44100, curve_steepness=5):
    
    num_samples = int(duration_sec * sample_rate)
    t = np.linspace(0, 1, num_samples)
    fade_curve = (np.exp(curve_steepness * t) - 1) / (np.exp(curve_steepness) - 1)
    
    return fade_curve

def exponential_fade_out(duration_sec, sample_rate=44100, curve_steepness=5):

    num_samples = int(duration_sec * sample_rate)
    t = np.linspace(1, 0, num_samples)
    fade_curve = (np.exp(curve_steepness * t) - 1) / (np.exp(curve_steepness) - 1)
    
    return fade_curve