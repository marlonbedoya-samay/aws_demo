import numpy as np
from PyEMD import EMD
from scipy.stats import kurtosis, skew, entropy


class PostEmdResidualActivity2:
    """
    Computa las características de Post-EMD Residual Activity (PERA) directamente
    sobre una matriz acústica (n_samples x n_bands).
    """

    def __init__(self, mode='hf'):
        """
        Inicializa el extractor de características PERA.

        Parameters:
        -----------
        mode : str, optional (default='hf')
            Modo de extracción de componentes IMF:
            - 'hf': Componentes de alta frecuencia (IMF0 + IMF1)
            - 'lf': Componentes de frecuencia intermedia/baja (IMF2 + IMF3)
        """
        if mode not in ['hf', 'lf']:
            raise ValueError("El parámetro 'mode' debe ser 'hf' o 'lf'")
        self.mode = mode
        # Sufijo capitalizado para camelCase: 'hf' -> 'Hf', 'lf' -> 'Lf'
        self.suffix = mode.capitalize()

    def _zero_metrics(self):
        """Diccionario de métricas en cero (usado en fallbacks y errores)."""
        return {
            'peraEnergy': 0.0,
            'peraVariance': 0.0,
            'peraEntropy': 0.0,
            'peraKur': 0.0,
            'peraSkew': 0.0,
        }

    def compute_pera(self, signalData):
        """
        Calcula métricas PERA base para una señal 1D.

        Notas de diseño:
        - El EMD se aplica sobre la señal temporal (largo = n_samples).
        - Se usa el número REAL de IMFs que devuelve el EMD; no se hace padding
          con ceros, de modo que los fallbacks sí operan cuando la señal se
          descompone en pocas IMFs (señales cortas o muy suaves).
        """
        signalData = np.asarray(signalData, dtype=float)

        # Señal degenerada (constante o vacía): no hay nada que descomponer.
        if signalData.size == 0 or np.std(signalData) < 1e-12:
            return self._zero_metrics()

        emd = EMD()
        try:
            imfs = emd(signalData)
            num_imfs = imfs.shape[0]

            if num_imfs == 0:
                component = signalData
            elif self.mode == 'hf':
                # Alta frecuencia: primeras IMFs.
                if num_imfs >= 2:
                    component = imfs[0] + imfs[1]
                else:
                    component = imfs[0]
            else:  # mode == 'lf'
                # Frecuencia intermedia/baja: cae al último IMF disponible
                # cuando no hay suficientes componentes.
                if num_imfs >= 4:
                    component = imfs[2] + imfs[3]
                elif num_imfs == 3:
                    component = imfs[2]
                else:  # 1 o 2 IMFs
                    component = imfs[-1]

        except Exception as e:
            print('❌🍐 Error Generating IMFs EMD')
            print(e)
            return self._zero_metrics()

        pera_metrics = {}

        # 1. Energía
        pera_metrics["peraEnergy"] = float(np.sum(np.square(component)))

        # 2. Varianza
        pera_metrics["peraVariance"] = float(np.var(component))

        # 3. Entropía de Shannon
        nBins = 10
        hist, _ = np.histogram(component, bins=nBins)
        probabilities = hist / (np.sum(hist) + 1e-10)
        pk = probabilities[probabilities > 0]
        pera_metrics["peraEntropy"] = float(entropy(pk, base=2)) if pk.size else 0.0

        # 4. Kurtosis y Skewness (con guardia anti-NaN para componentes planos)
        if np.std(component) < 1e-12:
            pera_metrics["peraKur"] = 0.0
            pera_metrics["peraSkew"] = 0.0
        else:
            pera_metrics["peraKur"] = float(kurtosis(component))
            pera_metrics["peraSkew"] = float(skew(component))

        return pera_metrics

    def compute_weighted_features(self, acoustic_matrix):
        """
        Calcula las métricas pesadas por energía sobre todas las bandas.
        """
        pera_metrics_all = []
        weights = []

        for band in acoustic_matrix.T:
            pera = self.compute_pera(band)
            energy = np.sum(np.square(band))
            weights.append(energy)
            pera_metrics_all.append(pera)

        weights = np.array(weights, dtype=float)
        total_weight = np.sum(weights)

        if total_weight == 0:
            return {f"{key}Weighted{self.suffix}": 0.0
                    for key in pera_metrics_all[0].keys()}

        weights /= total_weight

        pera_weighted = {}
        for key in pera_metrics_all[0].keys():
            pera_weighted[f"{key}Weighted{self.suffix}"] = float(np.sum([
                pera[key] * w for pera, w in zip(pera_metrics_all, weights)
            ]))

        return pera_weighted

    def compute_range_features(self, acoustic_matrix):
        """
        Calcula métricas por rangos de frecuencia (Low, Mid, High).

        Los cortes suponen 10 bandas -> split 3 / 4 / 3.
        """
        low_freq = acoustic_matrix[:, 0:3]
        mid_freq = acoustic_matrix[:, 3:7]
        high_freq = acoustic_matrix[:, 7:]

        pera_low = self.compute_pera(np.mean(low_freq, axis=1))
        pera_mid = self.compute_pera(np.mean(mid_freq, axis=1))
        pera_high = self.compute_pera(np.mean(high_freq, axis=1))

        combined = {}
        for key, val in pera_low.items():
            combined[f'{key}Low{self.suffix}'] = val
        for key, val in pera_mid.items():
            combined[f'{key}Mid{self.suffix}'] = val
        for key, val in pera_high.items():
            combined[f'{key}High{self.suffix}'] = val

        # Ratios de energía
        epsilon = 1e-10
        combined[f'peraHighLowRatio{self.suffix}'] = (
            pera_high['peraEnergy'] / (pera_low['peraEnergy'] + epsilon)
        )
        combined[f'peraMidLowRatio{self.suffix}'] = (
            pera_mid['peraEnergy'] / (pera_low['peraEnergy'] + epsilon)
        )

        return combined

    def extract_features(self, acoustic_matrix):
        """
        Punto de entrada principal que devuelve un diccionario plano en camelCase.
        """
        acoustic_matrix = np.asarray(acoustic_matrix, dtype=float)
        if acoustic_matrix.ndim != 2:
            raise ValueError("acoustic_matrix debe ser 2D (n_samples x n_bands)")

        weighted_features = self.compute_weighted_features(acoustic_matrix)
        range_features = self.compute_range_features(acoustic_matrix)

        return {**weighted_features, **range_features}