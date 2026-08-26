from .concavity_feature_extractor import ConcavityFeatureExtractor
from .spectral_entropy import spectral_entropy
import numpy as np


class MangoConsensusNotFoundError(Exception):
    """Raised when no accelerometer band has a valid MANGO exponential-decay
    candidate -- see specs/2026-08-26-error-mango-sin-bandas/requirements.md."""
    pass


def review_measurement_quality(normalized_acc, fs, verbose: bool = False):
    quality_metadata = {}

    entropies = []
    axis_names = ['x', 'y', 'z']
    
    for i in range(normalized_acc.shape[1]):
        se_axis = spectral_entropy(normalized_acc[:, i], fs, method='welch')
        entropies.append(se_axis)
        quality_metadata[f'spectral_entropy_{axis_names[i]}'] = se_axis

    min_entropy_axis = np.argmin(entropies)
    avg_se = np.mean(entropies)
    quality_metadata['avg_spectral_entropy'] = avg_se

    if verbose:
        print(f"📊 Spectral Entropy -> X: {entropies[0]:.3f} | Y: {entropies[1]:.3f} | Z: {entropies[2]:.3f}")
        print(f"   Promedio: {avg_se:.3f}")
    
    extractor = ConcavityFeatureExtractor(
        resolution       = fs,
        tau_range        = (0.1, 3.0),
        min_amplitude    = 0.1,
        window_durations = [10, 8, 6], 
        voting_strategy  = 'weighted_overlap',
        savgol_window    = 10,
        savgol_polyorder = 3
    )
    
    if verbose:
        print(50*'=')
        print(f'🥭 Extracting MANGO features')
        print(50*'=')
    
    band_candidates = []

    for band_idx in range(normalized_acc.shape[1]):
        candidates = extractor.detect_exponential_segment(
            signal   = normalized_acc[:, band_idx],
            band_idx = band_idx
        )
        band_candidates.append(candidates)

        if verbose:
            if candidates:
                best = candidates[0]
                print(f"Banda {band_idx}: {len(candidates)} candidatos encontrados")
                print(f"  Mejor → muestras [{best.start_idx} : {best.end_idx}]"
                    f"  |  tiempo [{best.start_idx/fs:.1f}s : {best.end_idx/fs:.1f}s]")
                print(f"           tau={best.tau:.3f}s  |  R²={best.r_squared:.4f}"
                    f"  |  duración={best.duration_seconds:.2f}s")
            else:
                print(f"Banda {band_idx}: ⚠️  Sin candidatos")

    consensus_segment, voting_info = extractor.multi_band_voting(band_candidates)

    if consensus_segment is None:
        raise MangoConsensusNotFoundError(
            "ninguna banda del acelerometro tiene un candidato MANGO valido -- "
            "no se puede calcular la calidad de la medicion"
        )

    concavity_features = extractor.extract_concavity_features_cross_band(
        signal_matrix    = normalized_acc.T,
        consensus_segment = consensus_segment,
        voting_info      = voting_info
    )

    confidence_metrics = extractor.calculate_concavity_confidence(
        band_candidates   = band_candidates,
        consensus_segment = consensus_segment,
        voting_info       = voting_info
    )

    quality_metadata.update({**concavity_features, **confidence_metrics})

    high_confidence = quality_metadata['confidence_percentage'] > 40
    low_noise = avg_se < 0.6  # SE < 0.6 suele indicar señal con estructura clara
    
    is_optimal = False
    if high_confidence and low_noise:
        is_optimal = True
    elif verbose and not low_noise:
        print(f"⚠️  Measurement rejected due to high noise (SE: {avg_se:.2f})")

    return is_optimal, quality_metadata, min_entropy_axis