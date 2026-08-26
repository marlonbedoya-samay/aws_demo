import numpy as np
from collections import Counter
from math import factorial
from scipy.signal import welch
from scipy.stats import spearmanr

class EntropyProfile:
    """
    Extracts acoustic feature profiles (PE, SE, CF, EP) from signals
    with shape (T, n_bands). All output keys are returned in PascalCase.
    """

    def __init__(self, fs=10, pe_order=5, pe_delay=1):
        self.fs = fs
        self.pe_order = pe_order
        self.pe_delay = pe_delay

    # ── Base Calculation Methods (1D) ──────────────────────────────────────

    @staticmethod
    def permutation_entropy(x, order=3, delay=1, normalize=True):
        """
        Calculates Permutation Entropy for a 1D signal.
        """
        x = np.asarray(x)
        n = len(x)

        if n < (order - 1) * delay + 1:
            return np.nan

        embedded = np.array([
            x[i : i + order * delay : delay]
            for i in range(n - (order - 1) * delay)
        ])

        patterns = [tuple(np.argsort(v)) for v in embedded]
        counts = Counter(patterns)
        probs = np.array(list(counts.values()), dtype=float)
        probs /= probs.sum()

        pe = -np.sum(probs * np.log2(probs))
        if normalize:
            pe /= np.log2(factorial(order))
        return pe

    @staticmethod
    def spectral_entropy(x, fs=10, nperseg=256, normalize=True, eps=1e-12):
        """
        Calculates Spectral Entropy for a 1D signal using Welch's method.
        """
        x = np.asarray(x, dtype=float)
        x = x - np.mean(x)  # Explicitly remove DC component

        _, psd = welch(x, fs=fs, nperseg=min(nperseg, len(x)))

        psd_sum = np.sum(psd)
        if psd_sum == 0:  # Flat signal: entropy = 0
            return 0.0

        p = psd / (psd_sum + eps)
        se = -np.sum(p * np.log2(p + eps))

        if normalize:
            se /= np.log2(len(p))

        return float(se)

    # ── Feature Extraction ──────────────────────────────────────────────────

    def get_features(self, acoustic_matrix: np.ndarray) -> dict:
        """
        Extracts all acoustic features from the matrix.
        
        Args:
            acoustic_matrix: Array of shape (nsamples, nbands).
            
        Returns:
            dict: Dictionary with PascalCase keys and computed feature values.
        """
        if acoustic_matrix.size == 0 or len(acoustic_matrix.shape) < 2:
            return {}

        features = {}
        X = acoustic_matrix
        n_samples, n_bands = X.shape

        # 1. Permutation Entropy (PE) per band
        pe_values = []
        for b in range(n_bands):
            val = self.permutation_entropy(X[:, b], order=self.pe_order, delay=self.pe_delay)
            features[f"PeBand{b+1}"] = val
            pe_values.append(val)
        
        pe_values = np.array(pe_values)

        # 2. Spectral Entropy (SE) per band + Global Stats
        se_values = []
        for b in range(n_bands):
            val = self.spectral_entropy(X[:, b], fs=self.fs)
            features[f"SeBand{b+1}"] = val
            se_values.append(val)
        
        se_values = np.array(se_values)
        features.update({
            "SeMean": se_values.mean(),
            "SeStd": se_values.std(),
            "SeMax": se_values.max(),
            "SeMin": se_values.min(),
            "SeRange": np.ptp(se_values)
        })

        # 3. Cross-Frequency (CF) - Spearman correlation
        # Adjacent bands
        for i in range(n_bands - 1):
            rho, _ = spearmanr(X[:, i], X[:, i + 1])
            features[f"CfSpearB{i+1}B{i+2}"] = rho

        # Strategic pairs
        for i, j in [(0, 5), (0, 9), (2, 7), (4, 9)]:
            if i < n_bands and j < n_bands:
                rho, _ = spearmanr(X[:, i], X[:, j])
                features[f"CfSpearB{i+1}B{j+1}"] = rho

        # 4. Entropy Profile (EP) - PE vector analysis
        # Check for NaNs before polyfit
        is_pe_valid = not np.isnan(pe_values).any()
        
        features.update({
            "EpSlope": np.polyfit(np.arange(len(pe_values)), pe_values, 1)[0] if is_pe_valid else np.nan,
            "EpStd": np.std(pe_values),
            "EpRange": np.ptp(pe_values),
            "EpArgmax": float(np.nanargmax(pe_values) + 1) if not np.isnan(pe_values).all() else np.nan,
            "EpArgmin": float(np.nanargmin(pe_values) + 1) if not np.isnan(pe_values).all() else np.nan,
        })

        return features