import numpy as np

def percentage_energy(signals_db: np.ndarray) -> np.ndarray:
    """
    Calculates the percentage of energy contributed by each band/cluster
    relative to the total energy.

    Parameters
    ----------
    signals_db : array-like, shape (n_bands, n_samples)
        Matrix where each row is the signal in dB of a frequency band or cluster.

    Returns
    -------
    np.ndarray, shape (n_bands,)
        Vector with the percentage of energy per band summing to 100%.

    Notes
    -----
    There are two main ways to calculate these percentages:

    1. Based on squared energy (more common in signal processing):
       percentage = (band_energy²) / Σ(band_energy²) × 100

    2. Based on linear energy:
       percentage = band_energy / Σ(band_energy) × 100
    """
    signals_db = np.asarray(signals_db)
    if signals_db.ndim != 2:
        raise ValueError(
            "signals_db must be a 2D matrix (n_bands x n_samples).")

    # Convert from dB to linear amplitude
    linear = 10 ** (signals_db / 20)

    # Energy per band: sqrt(sum(amplitude²))
    energy_bands = np.sqrt(np.sum(linear ** 2, axis=1))

    # Option 1: Percentage based on squared energy (recommended)
    # Squared energy is proportional to power
    # energy_squared = energy_bands ** 2
    # total_energy_squared = np.sum(energy_squared)
    # percentages = (energy_squared / total_energy_squared) * 100

    # Option 2: Percentage based on linear energy
    total_energy = np.sum(energy_bands)
    percentages = (energy_bands / total_energy) * 100

    output = {
        "EnergyPercentageV0": percentages
    }
    
    return output