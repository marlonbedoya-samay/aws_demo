"""
Concavity Feature Extractor Module
Detects and characterizes forced expiration segments in multi-band acoustic signals
for Small Airways Disease (Concavity) detection in spirometry maneuvers.

MANGO (Multi-band Airway Noise-decay Gradient Optimizer) es un algoritmo que procesa señales acústicas
respiratorias en múltiples bandas de frecuencia simultáneamente, caracterizando el decaimiento exponencial 
(noise-decay) del ruido respiratorio capturado durante exhalación forzada mediante ajuste del modelo 
y = A·exp(-t/τ) + C. El sistema calcula gradientes temporales (primera y segunda derivada) para extraer 
pendientes y curvaturas que revelan la dinámica de las vías respiratorias (airway), y optimiza la detección 
del mejor segmento exponencial mediante búsqueda exhaustiva de ventanas candidatas, scoring compuesto por calidad 
de ajuste, y fusión multi-banda por votación ponderada para consenso robusto. 🥭

Author: Sebastian Carvalho Salazar
Date: October 2025
Version: 1.0.0
"""

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
from scipy.signal import savgol_filter
from typing import Dict, List, Tuple, Optional, Literal
import logging
from dataclasses import dataclass
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from scipy.stats import entropy

logger = logging.getLogger(__name__)

@dataclass
class ExponentialCandidate:
    """Stores information about a detected exponential segment"""
    start_idx: int
    end_idx: int
    tau: float
    A: float
    C: float
    rmse: float
    r_squared: float
    duration_seconds: float
    band_idx: int
    
    def get_segment_range(self) -> Tuple[int, int]:
        """Returns (start, end) indices"""
        return (self.start_idx, self.end_idx)
    
    def score(self, weight_duration: float = 0.4, weight_position: float = 0.3, 
              weight_fit: float = 0.3) -> float:
        """Calculate composite score for ranking candidates"""
        # Normalize duration (higher is better)
        duration_score = min(self.duration_seconds / 3.0, 1.0)
        
        # Normalize position (earlier is better)
        position_score = 1.0 - (self.start_idx / 1000.0)  # Assuming max ~1000 samples
        position_score = max(0.0, min(position_score, 1.0))
        
        # Fit quality (higher R² is better)
        fit_score = self.r_squared
        
        return (weight_duration * duration_score + 
                weight_position * position_score + 
                weight_fit * fit_score)

class ConcavityFeatureExtractor:
    """
    Complete module for Concavity feature extraction from 
    multi-band acoustic spirometry signals (Segment S2: FVL/FVC).
    
    Pipeline:
    1. Exponential decay detection per band
    2. Multi-band voting and segment fusion
    3. Derivative characterization (slopes, curvature, inflection points)
    4. Cross-band concavity feature aggregation
    5. Visualization suite
    """
    
    def __init__(self,
                 resolution: float = 10.0,
                 tau_range: Tuple[float, float] = (0.1, 3.0),
                 min_amplitude: float = 0.1,
                 window_durations: List[float] = None,
                 voting_strategy: Literal['weighted_overlap', 'majority', 'best_score'] = 'weighted_overlap',
                 savgol_window: int = 11,
                 savgol_polyorder: int = 3):
        """
        Initialize Concavity Feature Extractor.
        
        Args:
            resolution: Sampling rate in Hz (samples per second)
            tau_range: Physiological constraints for tau (decay constant) in seconds
            min_amplitude: Minimum amplitude for valid exponential detection
            window_durations: List of window durations to test in seconds (e.g., [3.0, 2.5, 2.0, 1.5])
            voting_strategy: Method for fusing multi-band detections
            savgol_window: Window length for Savitzky-Golay filter (must be odd)
            savgol_polyorder: Polynomial order for Savitzky-Golay filter
        """
        self.resolution = resolution
        self.tau_range = tau_range
        self.min_amplitude = min_amplitude
        self.window_durations = window_durations or list(np.arange(12.0, 3.5, -0.5))
        self.voting_strategy = voting_strategy
        self.savgol_window = savgol_window if savgol_window % 2 == 1 else savgol_window + 1
        self.savgol_polyorder = savgol_polyorder
        
        logger.info(f"ConcavityFeatureExtractor initialized with resolution={resolution}Hz")
        logger.info(f"  Tau range: {tau_range}s")
        logger.info(f"  Window durations: {window_durations}")
        logger.info(f"  Voting strategy: {voting_strategy}")
    
    @staticmethod
    def exponential_model(t: np.ndarray, A: float, tau: float, C: float) -> np.ndarray:
        """
        Exponential decay model: y(t) = A * exp(-t/tau) + C
        
        Args:
            t: Time array
            A: Amplitude
            tau: Decay time constant
            C: Offset
            
        Returns:
            Model predictions
        """
        return A * np.exp(-t / tau) + C
    
    def detect_exponential_segment(self, signal: np.ndarray, band_idx: int = 0) -> List[ExponentialCandidate]:
        """
        Detect exponential decay segments in a single band signal.
        Searches for segments fitting exponential model with physiological constraints:
        - Tau within specified range
        - Negative initial slope (decreasing signal)
        - Minimum amplitude requirement
        Prioritizes longer durations and earlier positions.
        Args:
            signal: 1D signal array
            band_idx: Band index for tracking
            
        Returns:
            List of ExponentialCandidate objects, sorted by score (best first)
        """

        n_samples = len(signal)
        candidates = []
        
        # print(f"Detecting exponential segments in band {band_idx}")
        # print(f"Signal length: {n_samples} samples ({n_samples/self.resolution:.2f}s)")
        
        # Convert window durations to samples
        window_samples = [int(dur * self.resolution) for dur in self.window_durations]
        
        # Try different window sizes, prioritizing longer ones
        for window_size in sorted(window_samples, reverse=True):
            if window_size > n_samples:
                continue
            
            # Slide window through signal with 50% overlap
            step = max(1, window_size // 2)
            
            for start_idx in range(0, n_samples - window_size + 1, step):
                end_idx = start_idx + window_size
                segment = signal[start_idx:end_idx]
                
                # Time array for fitting
                t = np.arange(len(segment)) / self.resolution
                
                # Initial parameter guesses
                A_init = segment.max() - segment.min()
                tau_init = 1.0
                C_init = segment.mean()
                
                # Skip if amplitude too small
                if abs(A_init) < self.min_amplitude:
                    continue
                
                try:
                    # Fit exponential with physiological bounds
                    popt, pcov = curve_fit(
                        self.exponential_model,
                        t, segment,
                        p0=[A_init, tau_init, C_init],
                        bounds=(
                            [-np.inf, self.tau_range[0], -np.inf],  # Lower bounds
                            [np.inf, self.tau_range[1], np.inf]     # Upper bounds
                        ),
                        maxfev=2000
                    )
                    
                    A_fit, tau_fit, C_fit = popt
                    
                    # Check for negative initial slope (decreasing)
                    predicted = self.exponential_model(t, A_fit, tau_fit, C_fit)
                    initial_slope = (predicted[1] - predicted[0]) / (t[1] - t[0])
                    
                    if initial_slope >= 0:
                        continue
                    
                    # Calculate fit quality metrics
                    residuals = segment - predicted
                    rmse = np.sqrt(np.mean(residuals**2))
                    ss_res = np.sum(residuals**2)
                    ss_tot = np.sum((segment - np.mean(segment))**2)
                    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
                    
                    # Only keep good fits
                    # if r_squared > 0.6:
                    # Es preferible tenerlo, sin embargo, en caso de tener señales de mala calidad,
                    # Activar el Threshold genera datos nulos en la tabla de medidas derivadas.
                    candidate = ExponentialCandidate(
                        start_idx=start_idx,
                        end_idx=end_idx,
                        tau=tau_fit,
                        A=A_fit,
                        C=C_fit,
                        rmse=rmse,
                        r_squared=r_squared,
                        duration_seconds=len(segment) / self.resolution,
                        band_idx=band_idx
                    )
                    candidates.append(candidate)
                
                except Exception as e:
                    continue
        
        # Sort candidates by composite score
        candidates.sort(key=lambda c: c.score(), reverse=True)
        
        #print(f"Found {len(candidates)} valid exponential segments")
        if candidates:
            pass
            # best = candidates[0]
            # print(f"Best: tau={best.tau:.3f}s, R²={best.r_squared:.3f}, "
            #       f"duration={best.duration_seconds:.2f}s")
        
        return candidates
    
    def calculate_iou(self, seg1: Tuple[int, int], seg2: Tuple[int, int]) -> float:
        """
        Calculate Intersection over Union (IoU) between two segments.
        Args:
            seg1: (start, end) indices of first segment
            seg2: (start, end) indices of second segment
        Returns:
            IoU value between 0 and 1
        """

        start1, end1 = seg1
        start2, end2 = seg2
        
        # Calculate intersection
        intersection_start = max(start1, start2)
        intersection_end = min(end1, end2)
        intersection = max(0, intersection_end - intersection_start)
        
        # Calculate union
        union_start = min(start1, start2)
        union_end = max(end1, end2)
        union = union_end - union_start
        
        return intersection / union if union > 0 else 0.0

    def multi_band_voting(self, 
                        band_candidates: List[List[ExponentialCandidate]]) -> Tuple[Optional[Tuple[int, int]], Dict]:
        """
        Fuse segment detections from multiple bands using voting strategies.
        """
        # Get best candidate per band
        best_per_band = []
        for band_idx, candidates in enumerate(band_candidates):
            if candidates:
                best_per_band.append(candidates[0])
        
        if not best_per_band:
            # print(f"❌ No valid segments found in any band")
            return None, {'n_bands_detected': 0}
        
        # Si solo hay 1 banda con detección, usarla directamente
        if len(best_per_band) == 1:
            single_candidate = best_per_band[0]
            consensus_segment = single_candidate.get_segment_range()
            voting_info = {
                'n_bands_detected': 1,
                'consensus_segment': consensus_segment,
                'confidence': single_candidate.r_squared,  # Usar R² como confianza
                'iou_matrix': np.array([[1.0]]),
                'mean_iou': 1.0,
                'fallback_mode': 'single_band'
            }
            # print(f"⚠️ Only 1 band detected - using single band as consensus")
            return consensus_segment, voting_info
        
        n_bands = len(best_per_band)
        
        # Calculate IoU matrix
        iou_matrix = np.zeros((n_bands, n_bands))
        n_detected = iou_matrix.shape[0]
        for i in range(n_detected):
            for j in range(n_bands):
                seg_i = best_per_band[i].get_segment_range()
                seg_j = best_per_band[j].get_segment_range()
                iou_matrix[i, j] = self.calculate_iou(seg_i, seg_j)
        
        # Apply voting strategy
        if self.voting_strategy == 'weighted_overlap':
            # Weight by R² and average overlapping segments
            weights = np.array([c.r_squared for c in best_per_band])
            weighted_starts = np.average([c.start_idx for c in best_per_band], weights=weights)
            weighted_ends = np.average([c.end_idx for c in best_per_band], weights=weights)
            consensus_segment = (int(weighted_starts), int(weighted_ends))
            
            # Calculate confidence
            mean_iou = np.mean(iou_matrix[np.triu_indices(n_bands, k=1)])
            
            # NUEVO: Si el IoU es muy bajo, usar el mejor candidato individual
            if mean_iou < 0.3:  # Umbral de IoU muy bajo
                # print(f"   ⚠️ Low IoU ({mean_iou:.3f}) - using best individual candidate")
                best_candidate = max(best_per_band, key=lambda c: c.score())
                consensus_segment = best_candidate.get_segment_range()
                confidence = best_candidate.r_squared
                voting_info = {
                    'n_bands_detected': n_bands,
                    'consensus_segment': consensus_segment,
                    'confidence': confidence,
                    'iou_matrix': iou_matrix,
                    'mean_iou': mean_iou,
                    'fallback_mode': 'best_individual'
                }
                return consensus_segment, voting_info
            
            confidence = mean_iou
        else:
            raise ValueError(f"Unknown voting strategy: {self.voting_strategy}")
        
        voting_info = {
            'n_bands_detected': n_bands,
            'consensus_segment': consensus_segment,
            'confidence': confidence,
            'iou_matrix': iou_matrix,
            'mean_iou': mean_iou,
            'fallback_mode': None
        }
        
        return consensus_segment, voting_info    

    def calculate_derivatives(self, signal: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        Calculate first and second derivatives using Savitzky-Golay filter.
        Args:
            signal: 1D signal array
        Returns:
            Tuple of (first_derivative, second_derivative)
        """
        # Adjust window size if signal is too short
        window = min(self.savgol_window, len(signal) - 1)
        if window % 2 == 0:
            window -= 1
        window = max(3, window)  # Minimum window size
        
        polyorder = min(self.savgol_polyorder, window - 1)
        
        try:
            # First derivative (slopes/flow)
            first_deriv = savgol_filter(signal, window, polyorder, deriv=1, 
                                       delta=1.0/self.resolution)
            
            # Second derivative (curvature)
            second_deriv = savgol_filter(signal, window, polyorder, deriv=2, 
                                        delta=1.0/self.resolution)
            
            return first_deriv, second_deriv
        
        except Exception as e:
            logger.warning(f"Error calculating derivatives: {e}")
            return np.zeros_like(signal), np.zeros_like(signal)
    
    def find_inflection_points(self, second_derivative: np.ndarray) -> List[int]:
        """
        Find inflection points by detecting sign changes in second derivative.
        Args:
            second_derivative: Second derivative array
        Returns:
            List of indices where inflection points occur
        """
        inflection_indices = []
        
        for i in range(1, len(second_derivative)):
            # Check for sign change
            if second_derivative[i-1] * second_derivative[i] < 0:
                inflection_indices.append(i)
        return inflection_indices

    def characterize_segment_derivatives(self, 
                                        signal: np.ndarray, 
                                        segment: Tuple[int, int],
                                        band_idx: int = 0) -> Dict:
        """
        Characterize derivatives of a segmented signal.
        Extracts ONLY inter-quartile ratios (no absolute values).
        
        Args:
            signal: Full 1D signal array
            segment: (start, end) indices of segment to analyze
            band_idx: Band index for labeling
            
        Returns:
            Dictionary with only ratio features
        """
        start, end = segment
        seg_signal = signal[start:end]
        
        # print(f"Characterizing derivatives for band {band_idx}")
        # print(f"Segment length: {len(seg_signal)} samples")
        
        features = {}
        
        # Calculate derivatives
        first_deriv, second_deriv = self.calculate_derivatives(seg_signal)
        
        # Find inflection points
        inflection_points = self.find_inflection_points(second_deriv)
        features[f'band_{band_idx}_n_inflection_points'] = len(inflection_points)
        
        # print(f"Found {len(inflection_points)} inflection points")
        
        # Divide into quartiles
        n_samples = len(seg_signal)
        quartile_size = n_samples // 4
        
        if quartile_size < 3:
            logger.warning(f"Segment too short for quartile analysis: {n_samples} samples")
            return features
        
        quartiles = {
            'Q1': (0, quartile_size),
            'Q2': (quartile_size, 2 * quartile_size),
            'Q3': (2 * quartile_size, 3 * quartile_size),
            'Q4': (3 * quartile_size, n_samples)
        }
        
        # Calculate means per quartile (temporary, not stored)
        q_stats = {}
        for q_name, (q_start, q_end) in quartiles.items():
            q_signal = seg_signal[q_start:q_end]
            q_first_deriv = first_deriv[q_start:q_end]
            q_second_deriv = second_deriv[q_start:q_end]
            
            q_stats[q_name] = {
                'slope_mean': np.mean(q_first_deriv),
                'curvature_mean': np.mean(q_second_deriv),
                'entropy': entropy(np.histogram(q_signal, bins=10, density=True)[0], base=2)
            }
        
        # Calculate ONLY inter-quartile ratios (indicators of obstruction)
        # Q1/Q4 ratio (early vs late expiration)
        features[f'band_{band_idx}_Q1_Q4_slope_ratio'] = (
            q_stats['Q1']['slope_mean'] / (q_stats['Q4']['slope_mean'] + 1e-10)
        )
        
        # Q2/Q3 ratio (mid-expiration dynamics)
        features[f'band_{band_idx}_Q2_Q3_slope_ratio'] = (
            q_stats['Q2']['slope_mean'] / (q_stats['Q3']['slope_mean'] + 1e-10)
        )
        
        # Q1/Q4 curvature ratio
        features[f'band_{band_idx}_Q1_Q4_curvature_ratio'] = (
            q_stats['Q1']['curvature_mean'] / (q_stats['Q4']['curvature_mean'] + 1e-10)
        )
        
        # Q2/Q3 curvature ratio
        features[f'band_{band_idx}_Q2_Q3_curvature_ratio'] = (
            q_stats['Q2']['curvature_mean'] / (q_stats['Q3']['curvature_mean'] + 1e-10)
        )
        
        # Entropy ratios
        features[f'band_{band_idx}_Q1_Q4_entropy_ratio'] = (
            q_stats['Q1']['entropy'] / (q_stats['Q4']['entropy'] + 1e-10)
        )
        
        return features    
    
    def extract_concavity_features_cross_band(self,
                                    signal_matrix: np.ndarray,
                                    consensus_segment: Tuple[int, int],
                                    voting_info: Dict) -> Dict:
        """
        Extract aggregated Concavity features across all bands.
        Returns ONLY cross-band ratios and consensus metadata.
        
        Args:
            signal_matrix: Multi-band signal (n_bands, n_samples)
            consensus_segment: (start, end) consensus segment indices
            voting_info: Metadata from voting process
            
        Returns:
            Dictionary with consensus info + cross-band ratio statistics
        """
        # print(f"\nExtracting cross-band Concavity features")
        
        n_bands = signal_matrix.shape[0]
        start, end = consensus_segment
        
        # Only consensus metadata (no absolute values)
        features = {
            'concavity_consensus_start': start,
            'concavity_consensus_end': end,
            'concavity_consensus_duration': (end - start) / self.resolution,
            'concavity_n_bands_detected': voting_info['n_bands_detected'],
            'concavity_voting_confidence': voting_info['confidence'],
            'concavity_mean_iou': voting_info['mean_iou']
        }
        
        # Collect ratios per band (temporary storage)
        all_q1q4_slope_ratios = []
        all_q2q3_slope_ratios = []
        all_q1q4_curvature_ratios = []
        all_q2q3_curvature_ratios = []
        
        for band_idx in range(n_bands):
            band_signal = signal_matrix[band_idx, :]
            seg_signal = band_signal[start:end]
            
            # Get per-band ratios
            deriv_features = self.characterize_segment_derivatives(
                band_signal, consensus_segment, band_idx
            )
            features.update(deriv_features)  # Store per-band ratios
            
            # Collect for cross-band ratio statistics
            if f'band_{band_idx}_Q1_Q4_slope_ratio' in deriv_features:
                ratio = deriv_features[f'band_{band_idx}_Q1_Q4_slope_ratio']
                if not np.isnan(ratio):
                    all_q1q4_slope_ratios.append(ratio)
            
            if f'band_{band_idx}_Q2_Q3_slope_ratio' in deriv_features:
                ratio = deriv_features[f'band_{band_idx}_Q2_Q3_slope_ratio']
                if not np.isnan(ratio):
                    all_q2q3_slope_ratios.append(ratio)
            
            if f'band_{band_idx}_Q1_Q4_curvature_ratio' in deriv_features:
                ratio = deriv_features[f'band_{band_idx}_Q1_Q4_curvature_ratio']
                if not np.isnan(ratio):
                    all_q1q4_curvature_ratios.append(ratio)
            
            if f'band_{band_idx}_Q2_Q3_curvature_ratio' in deriv_features:
                ratio = deriv_features[f'band_{band_idx}_Q2_Q3_curvature_ratio']
                if not np.isnan(ratio):
                    all_q2q3_curvature_ratios.append(ratio)
        
        # Cross-band statistics of RATIOS
        if all_q1q4_slope_ratios:
            features['concavity_cross_band_Q1Q4_slope_ratio_mean'] = np.mean(all_q1q4_slope_ratios)
            features['concavity_cross_band_Q1Q4_slope_ratio_std'] = np.std(all_q1q4_slope_ratios)
            features['concavity_cross_band_Q1Q4_slope_ratio_max'] = np.max(all_q1q4_slope_ratios)
            features['concavity_cross_band_Q1Q4_slope_ratio_min'] = np.min(all_q1q4_slope_ratios)

        if all_q2q3_slope_ratios:
            features['concavity_cross_band_Q2Q3_slope_ratio_mean'] = np.mean(all_q2q3_slope_ratios)
            features['concavity_cross_band_Q2Q3_slope_ratio_std'] = np.std(all_q2q3_slope_ratios)

        if all_q1q4_curvature_ratios:
            features['concavity_cross_band_Q1Q4_curvature_ratio_mean'] = np.mean(all_q1q4_curvature_ratios)
            features['concavity_cross_band_Q1Q4_curvature_ratio_std'] = np.std(all_q1q4_curvature_ratios)

        if all_q2q3_curvature_ratios:
            features['concavity_cross_band_Q2Q3_curvature_ratio_mean'] = np.mean(all_q2q3_curvature_ratios)
            features['concavity_cross_band_Q2Q3_curvature_ratio_std'] = np.std(all_q2q3_curvature_ratios)

        # print(f"Extracted {len(features)} total concavity features (ratios only)")

        # # Al final del método, antes del return
        # features = {k: (v if not np.isnan(v) and not np.isinf(v) else 0.0) 
        #             for k, v in features.items()}
        
        return features
    
    # =================================================================
    # NUEVO METODO CONFIDENCE
    # =================================================================
    def calculate_concavity_confidence(self,
                                    band_candidates: List[List[ExponentialCandidate]],
                                    consensus_segment: Tuple[int, int],
                                    voting_info: Dict) -> Dict:
        """
        Calculate confidence percentage for concavity metrics based on exponential fit quality.
        
        This confidence score indicates whether MANGO features are reliable or if 
        the input signal quality is too poor for meaningful concavity analysis.
        
        Args:
            band_candidates: List of candidate lists per band
            consensus_segment: (start, end) consensus segment indices
            voting_info: Voting metadata from multi_band_voting
            
        Returns:
            Dictionary with confidence metrics (all keys prefixed with 'confidence_'):
            - confidence_percentage: Overall confidence (0-100%)
            - confidence_label: Quality label (Excellent/Good/Acceptable/Poor)
            - confidence_band_{idx}_r2: R² values per band
            - confidence_mean_r2: Mean R² across bands
            - confidence_std_r2: Std of R² across bands
            - confidence_min_r2: Minimum R² across bands
            - confidence_max_r2: Maximum R² across bands
            - confidence_n_bands_good_fit: Number of bands with R² > 0.7
            - confidence_n_bands_detected: Total number of bands with detection
        """
        
        # Collect R² values from best candidate per band
        r2_values = []
        confidence_dict = {}
        
        for band_idx, candidates in enumerate(band_candidates):
            if candidates:
                best_candidate = candidates[0]
                r2 = best_candidate.r_squared
                r2_values.append(r2)
                confidence_dict[f'confidence_band_{band_idx}_r2'] = round(r2, 4)
            else:
                confidence_dict[f'confidence_band_{band_idx}_r2'] = 0.0
        
        if not r2_values:
            return {
                'confidence_percentage': 0.0,
                'confidence_label': 'No Detection',
                'confidence_mean_r2': 0.0,
                'confidence_std_r2': 0.0,
                'confidence_min_r2': 0.0,
                'confidence_max_r2': 0.0,
                'confidence_n_bands_good_fit': 0,
                'confidence_n_bands_detected': 0,
                **confidence_dict
            }
        
        # Statistics
        mean_r2 = np.mean(r2_values)
        std_r2 = np.std(r2_values)
        min_r2 = np.min(r2_values)
        max_r2 = np.max(r2_values)
        n_bands_detected = len(r2_values)
        n_bands_good = sum(1 for r2 in r2_values if r2 > 0.7)
        
        # Calculate confidence percentage (weighted formula)
        # Components:
        # 1. Mean R² (70% weight) - average fit quality
        # 2. Voting confidence (20% weight) - consensus strength
        # 3. Consistency bonus (10% weight) - low std = consistent across bands
        
        r2_score = mean_r2 * 100  # 0-100
        voting_score = voting_info.get('confidence', 0.0) * 100  # 0-100
        consistency_score = max(0, 100 - (std_r2 * 200))  # Lower std = higher score
        
        confidence_percentage = (
            0.70 * r2_score +
            0.20 * voting_score +
            0.10 * consistency_score
        )
        
        # Apply penalty if too few bands have good fits
        if n_bands_good < len(r2_values) * 0.5:  # Less than 50% bands are good
            confidence_percentage *= 0.8  # 20% penalty
        
        # Determine quality label
        if confidence_percentage >= 85:
            label = "Excellent"
        elif confidence_percentage >= 70:
            label = "Good"
        elif confidence_percentage >= 50:
            label = "Acceptable"
        elif confidence_percentage >= 30:
            label = "Poor"
        else:
            label = "Very Poor"
        
        # Build final dictionary with confidence_ prefix
        confidence_dict.update({
            'confidence_percentage': round(confidence_percentage, 2),
            'confidence_label': label,
            'confidence_mean_r2': round(mean_r2, 4),
            'confidence_std_r2': round(std_r2, 4),
            'confidence_min_r2': round(min_r2, 4),
            'confidence_max_r2': round(max_r2, 4),
            'confidence_n_bands_good_fit': n_bands_good,
            'confidence_n_bands_detected': n_bands_detected
        })
        
        # Log results
        # print(f"\n{'='*60}")
        # print(f"🎯 CONCAVITY CONFIDENCE ASSESSMENT")
        # print(f"{'='*60}")
        # print(f"Overall Confidence: {confidence_percentage:.1f}% ({label})")
        # print(f"Mean R² across bands: {mean_r2:.3f}")
        # print(f"R² consistency (std): {std_r2:.3f}")
        # print(f"Bands with good fit (R²>0.7): {n_bands_good}/{n_bands_detected}")
        # print(f"Minimum R² (worst band): {min_r2:.3f}")
        # print(f"Maximum R² (best band): {max_r2:.3f}")
        
        # if confidence_percentage < 50:
        #     print(f"⚠️  WARNING: Low confidence - input signal quality may be poor")
        #     print(f"    Consider reviewing raw data or adjusting preprocessing")
        
        # print(f"{'='*60}\n")
        
        return confidence_dict

    def visualize_exponential_detection(self, 
                                        signal: np.ndarray, 
                                        candidates: List[ExponentialCandidate],
                                        band_idx: int = 0,
                                        top_n: int = 3,
                                        save_path: Optional[str] = None):
        """
        Visualize exponential decay detection with residuals and top-N comparison.
        
        Args:
            signal: 1D signal array
            candidates: List of ExponentialCandidate objects
            band_idx: Band index for title
            top_n: Number of top candidates to show
            save_path: Optional path to save figure
        """
        if not candidates:
            # print(f"No candidates to visualize for band {band_idx}")
            return
        
        fig = plt.figure(figsize=(15, 10))
        gs = gridspec.GridSpec(3, 2, figure=fig, hspace=0.3, wspace=0.3)
        
        # Time array
        t = np.arange(len(signal)) / self.resolution
        
        # Top candidates to show
        top_candidates = candidates[:min(top_n, len(candidates))]
        
        # Plot 1: Full signal with all candidate segments highlighted
        ax1 = fig.add_subplot(gs[0, :])
        ax1.plot(t, signal, 'k-', linewidth=1, alpha=0.7, label='Original Signal')
        
        colors = plt.cm.viridis(np.linspace(0, 1, len(top_candidates)))
        for idx, (candidate, color) in enumerate(zip(top_candidates, colors)):
            start, end = candidate.get_segment_range()
            ax1.axvspan(t[start], t[end], alpha=0.3, color=color, 
                    label=f'Candidate {idx+1} (R²={candidate.r_squared:.3f})')
        
        ax1.set_xlabel('Time (s)', fontsize=11)
        ax1.set_ylabel('Amplitude', fontsize=11)
        ax1.set_title(f'Band {band_idx}: Exponential Segment Detection - All Candidates', 
                    fontsize=12, fontweight='bold')
        ax1.legend(loc='best', fontsize=9)
        ax1.grid(True, alpha=0.3)
        
        # Plot 2-4: Top N candidates with fitted exponential and residuals
        for idx, candidate in enumerate(top_candidates):
            if idx >= 3:
                break
            
            row = (idx + 1) // 2 + 1
            col = (idx + 1) % 2
            
            ax = fig.add_subplot(gs[row, col])
            
            start, end = candidate.get_segment_range()
            seg_signal = signal[start:end]
            seg_t = np.arange(len(seg_signal)) / self.resolution
            
            # Fitted exponential
            fitted = self.exponential_model(seg_t, candidate.A, candidate.tau, candidate.C)
            
            # Plot signal and fit
            ax.plot(seg_t, seg_signal, 'ko-', markersize=3, linewidth=1, 
                alpha=0.6, label='Signal')
            ax.plot(seg_t, fitted, 'r-', linewidth=2, label='Exponential Fit')
            
            # Residuals
            residuals = seg_signal - fitted
            ax.fill_between(seg_t, fitted, seg_signal, alpha=0.3, color='orange', 
                        label='Residuals')
            
            # Stats text
            stats_text = (f'tau = {candidate.tau:.3f}s\n'
                        f'R² = {candidate.r_squared:.4f}\n'
                        f'RMSE = {candidate.rmse:.4f}\n'
                        f'Score = {candidate.score():.4f}')
            
            ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                fontsize=8, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
            
            ax.set_xlabel('Time (s)', fontsize=10)
            ax.set_ylabel('Amplitude', fontsize=10)
            ax.set_title(f'Candidate {idx+1} - Duration: {candidate.duration_seconds:.2f}s', 
                        fontsize=11, fontweight='bold')
            ax.legend(loc='upper right', fontsize=8)
            ax.grid(True, alpha=0.3)
        
        plt.suptitle(f'Exponential Decay Detection - Band {band_idx}', 
                    fontsize=14, fontweight='bold', y=0.995)
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            # print(f"Saved exponential detection plot to {save_path}")

    def visualize_multiband_voting(self,
                                signal_matrix: np.ndarray,
                                band_candidates: List[List[ExponentialCandidate]],
                                consensus_segment: Tuple[int, int],
                                voting_info: Dict,
                                save_path: Optional[str] = None):
        """
        Visualize multi-band voting with overlap matrix.
        
        Args:
            signal_matrix: Multi-band signal (n_bands, n_samples)
            band_candidates: List of candidate lists per band
            consensus_segment: (start, end) consensus segment
            voting_info: Voting metadata dictionary
            save_path: Optional path to save figure
        """
        n_bands = signal_matrix.shape[0]
        t = np.arange(signal_matrix.shape[1]) / self.resolution
        
        fig = plt.figure(figsize=(16, 8))
        gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[2, 1], hspace=0.3, wspace=0.3)
        
        # Plot 1: All bands with individual detections and consensus
        ax1 = fig.add_subplot(gs[0, 0])
        
        colors = plt.cm.tab10(np.arange(n_bands))
        
        # Normalize signals for visualization
        for band_idx in range(n_bands):
            signal = signal_matrix[band_idx, :]
            signal_norm = (signal - np.min(signal)) / (np.max(signal) - np.min(signal) + 1e-10)
            signal_norm = signal_norm + band_idx * 1.5  # Offset for visibility
            
            ax1.plot(t, signal_norm, color=colors[band_idx], linewidth=1, 
                    alpha=0.7, label=f'Band {band_idx}')
            
            # Highlight band's best detection
            if band_candidates[band_idx]:
                best = band_candidates[band_idx][0]
                start, end = best.get_segment_range()
                # ax1.axvspan(t[start], t[end], alpha=0.2, color=colors[band_idx])
                end_safe = min(end, len(t) - 1)
                ax1.axvspan(t[start], t[end_safe], alpha=0.2, color=colors[band_idx])
        
        # Highlight consensus segment
        consensus_start, consensus_end = consensus_segment
        ax1.axvspan(t[consensus_start], t[consensus_end], alpha=0.4, 
                color='red', linewidth=3, edgecolor='red', linestyle='--',
                label=f'Consensus (conf={voting_info["confidence"]:.3f})')
        
        ax1.set_xlabel('Time (s)', fontsize=11)
        ax1.set_ylabel('Normalized Amplitude (offset per band)', fontsize=11)
        ax1.set_title('Multi-Band Segment Detection with Consensus', 
                    fontsize=13, fontweight='bold')
        ax1.legend(loc='upper right', fontsize=9, ncol=2)
        ax1.grid(True, alpha=0.3)
        
        # Plot 2: IoU Overlap Matrix
        ax2 = fig.add_subplot(gs[0, 1])
        
        iou_matrix = voting_info.get('iou_matrix', np.eye(n_bands))
        
        im = ax2.imshow(iou_matrix, cmap='YlOrRd', aspect='auto', vmin=0, vmax=1)
        ax2.set_xlabel('Band', fontsize=10)
        ax2.set_ylabel('Band', fontsize=10)
        ax2.set_title(f'IoU Matrix\n(Mean={voting_info["mean_iou"]:.3f})', 
                    fontsize=11, fontweight='bold')
        
        plt.colorbar(im, ax=ax2, label='IoU Score')
        
        plt.suptitle(f'Multi-Band Voting: {self.voting_strategy}', 
                    fontsize=14, fontweight='bold', y=0.98)
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            # print(f"Saved voting visualization to {save_path}")


    def visualize_derivatives_analysis(self,
                                    signal: np.ndarray,
                                    segment: Tuple[int, int],
                                    band_idx: int = 0,
                                    save_path: Optional[str] = None):
        """
        Visualize derivative analysis with quartile ratios.
        
        Args:
            signal: 1D signal array
            segment: (start, end) segment indices
            band_idx: Band index for title
            save_path: Optional path to save figure
        """
        start, end = segment
        seg_signal = signal[start:end]
        seg_t = np.arange(len(seg_signal)) / self.resolution
        
        # Calculate derivatives
        first_deriv, second_deriv = self.calculate_derivatives(seg_signal)
        inflection_points = self.find_inflection_points(second_deriv)
        
        # Divide into quartiles
        n_samples = len(seg_signal)
        q_boundaries = [0, n_samples//4, n_samples//2, 3*n_samples//4, n_samples]
        
        # Calculate quartile statistics
        q_stats = {}
        for i, q_name in enumerate(['Q1', 'Q2', 'Q3', 'Q4']):
            q_start, q_end = q_boundaries[i], q_boundaries[i+1]
            q_stats[q_name] = {
                'slope_mean': np.mean(first_deriv[q_start:q_end]),
                'curvature_mean': np.mean(second_deriv[q_start:q_end]),
            }
        
        fig = plt.figure(figsize=(14, 10))
        gs = gridspec.GridSpec(3, 2, figure=fig, hspace=0.35, wspace=0.3)
        
        # Plot 1: Original signal with quartiles
        ax1 = fig.add_subplot(gs[0, :])
        ax1.plot(seg_t, seg_signal, 'b-', linewidth=2, label='Signal')
        
        colors_q = ['#ff9999', '#ffcc99', '#99ccff', '#99ff99']
        q_labels = ['Q1', 'Q2', 'Q3', 'Q4']
        for i in range(4):
            ax1.axvspan(seg_t[q_boundaries[i]], seg_t[q_boundaries[i+1]-1], 
                    alpha=0.2, color=colors_q[i], label=q_labels[i])
        
        ax1.set_ylabel('Amplitude', fontsize=11)
        ax1.set_title(f'Band {band_idx}: Segmented Signal with Quartiles', 
                    fontsize=12, fontweight='bold')
        ax1.legend(loc='upper right', fontsize=9)
        ax1.grid(True, alpha=0.3)
        
        # Plot 2: Slope ratios
        ax2 = fig.add_subplot(gs[1, 0])
        
        slope_ratios = {
            'Q1/Q4': q_stats['Q1']['slope_mean'] / (q_stats['Q4']['slope_mean'] + 1e-10),
            'Q2/Q3': q_stats['Q2']['slope_mean'] / (q_stats['Q3']['slope_mean'] + 1e-10),
            'Q1/Q2': q_stats['Q1']['slope_mean'] / (q_stats['Q2']['slope_mean'] + 1e-10),
            'Q3/Q4': q_stats['Q3']['slope_mean'] / (q_stats['Q4']['slope_mean'] + 1e-10),
        }
        
        valid_ratios = {k: v for k, v in slope_ratios.items() if not np.isnan(v)}
        if valid_ratios:
            ax2.barh(list(valid_ratios.keys()), list(valid_ratios.values()), color='#ff6b6b', alpha=0.7)
            ax2.axvline(x=1.0, color='k', linestyle='--', linewidth=2, label='Ratio=1')
            ax2.set_xlabel('Slope Ratio', fontsize=10)
            ax2.set_title('Inter-Quartile Slope Ratios\n(>1 = obstruction indicator)', 
                        fontsize=11, fontweight='bold')
            ax2.legend(fontsize=9)
            ax2.grid(True, alpha=0.3, axis='x')
        
        # Plot 3: Curvature ratios
        ax3 = fig.add_subplot(gs[1, 1])
        
        curv_ratios = {
            'Q1/Q4': q_stats['Q1']['curvature_mean'] / (q_stats['Q4']['curvature_mean'] + 1e-10),
            'Q2/Q3': q_stats['Q2']['curvature_mean'] / (q_stats['Q3']['curvature_mean'] + 1e-10),
        }
        
        valid_ratios = {k: v for k, v in curv_ratios.items() if not np.isnan(v)}
        if valid_ratios:
            ax3.barh(list(valid_ratios.keys()), list(valid_ratios.values()), color='#4ecdc4', alpha=0.7)
            ax3.axvline(x=1.0, color='k', linestyle='--', linewidth=2, label='Ratio=1')
            ax3.set_xlabel('Curvature Ratio', fontsize=10)
            ax3.set_title('Inter-Quartile Curvature Ratios', 
                        fontsize=11, fontweight='bold')
            ax3.legend(fontsize=9)
            ax3.grid(True, alpha=0.3, axis='x')
        
        # Plot 5: Inflection points overlay
        ax5 = fig.add_subplot(gs[2, 1])
        ax5.plot(seg_t, second_deriv, 'r-', linewidth=2, label='Curvature')
        ax5.axhline(y=0, color='k', linestyle='--', alpha=0.3)
        
        if inflection_points:
            inflection_t = seg_t[inflection_points]
            inflection_vals = second_deriv[inflection_points]
            ax5.scatter(inflection_t, inflection_vals, color='purple', s=100, 
                    marker='X', zorder=5, label=f'Inflections (n={len(inflection_points)})')
            
            for inf_t in inflection_t:
                ax5.axvline(x=inf_t, color='purple', linestyle=':', alpha=0.5)
        
        ax5.set_xlabel('Time (s)', fontsize=10)
        ax5.set_ylabel('2nd Derivative', fontsize=10)
        ax5.set_title('Curvature with Inflection Points', 
                    fontsize=11, fontweight='bold')
        ax5.legend(loc='best', fontsize=9)
        ax5.grid(True, alpha=0.3)
        
        plt.suptitle(f'Derivative Characterization (Ratios) - Band {band_idx}', 
                    fontsize=14, fontweight='bold', y=0.995)
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            # print(f"Saved derivatives analysis to {save_path}")


    def visualize_concavity_summary(self,
                                signal_matrix: np.ndarray,
                                concavity_features: Dict,
                                consensus_segment: Tuple[int, int],
                                save_path: Optional[str] = None):
        """
        Comprehensive concavity summary visualization focusing on RATIOS.
        
        Args:
            signal_matrix: Multi-band signal (n_bands, n_samples)
            concavity_features: Dictionary of extracted concavity features
            consensus_segment: (start, end) consensus segment
            save_path: Optional path to save figure
        """
        n_bands = signal_matrix.shape[0]
        
        fig = plt.figure(figsize=(16, 10))
        gs = gridspec.GridSpec(3, 3, figure=fig, hspace=0.4, wspace=0.35)
        
        # Plot 1: Q1/Q4 Slope ratios per band
        ax1 = fig.add_subplot(gs[0, 0])
        
        q1q4_slope_ratios = []
        bands_with_data = []
        
        for band_idx in range(n_bands):
            key = f'band_{band_idx}_Q1_Q4_slope_ratio'
            if key in concavity_features and not np.isnan(concavity_features[key]):
                q1q4_slope_ratios.append(concavity_features[key])
                bands_with_data.append(band_idx)
        
        if q1q4_slope_ratios:
            ax1.bar(range(len(q1q4_slope_ratios)), q1q4_slope_ratios, color='#ff6b6b', alpha=0.7)
            ax1.axhline(y=1.0, color='k', linestyle='--', linewidth=2, label='Ratio=1')
            ax1.set_xlabel('Band', fontsize=10)
            ax1.set_ylabel('Q1/Q4 Slope Ratio', fontsize=10)
            ax1.set_title('Early/Late Slope Ratio per Band\n(>1 = obstruction)', 
                        fontsize=11, fontweight='bold')
            ax1.set_xticks(range(len(q1q4_slope_ratios)))
            ax1.set_xticklabels([f'B{i}' for i in bands_with_data])
            ax1.legend(fontsize=9)
            ax1.grid(True, alpha=0.3, axis='y')
        
        # Plot 2: Q2/Q3 Slope ratios per band
        ax2 = fig.add_subplot(gs[0, 1])
        
        q2q3_slope_ratios = []
        for band_idx in bands_with_data:
            key = f'band_{band_idx}_Q2_Q3_slope_ratio'
            if key in concavity_features and not np.isnan(concavity_features[key]):
                q2q3_slope_ratios.append(concavity_features[key])
        
        if q2q3_slope_ratios:
            ax2.bar(range(len(q2q3_slope_ratios)), q2q3_slope_ratios, color='#4ecdc4', alpha=0.7)
            ax2.axhline(y=1.0, color='k', linestyle='--', linewidth=2)
            ax2.set_xlabel('Band', fontsize=10)
            ax2.set_ylabel('Q2/Q3 Slope Ratio', fontsize=10)
            ax2.set_title('Mid-Expiration Slope Ratio\n(Q2/Q3)', 
                        fontsize=11, fontweight='bold')
            ax2.set_xticks(range(len(q2q3_slope_ratios)))
            ax2.set_xticklabels([f'B{i}' for i in bands_with_data])
            ax2.grid(True, alpha=0.3, axis='y')
        
        # Plot 3: Q1/Q4 Curvature ratios
        ax3 = fig.add_subplot(gs[0, 2])
        
        q1q4_curv_ratios = []
        for band_idx in bands_with_data:
            key = f'band_{band_idx}_Q1_Q4_curvature_ratio'
            if key in concavity_features and not np.isnan(concavity_features[key]):
                q1q4_curv_ratios.append(concavity_features[key])
        
        if q1q4_curv_ratios:
            ax3.bar(range(len(q1q4_curv_ratios)), q1q4_curv_ratios, color='#ffcc99', alpha=0.7)
            ax3.axhline(y=1.0, color='k', linestyle='--', linewidth=2)
            ax3.set_xlabel('Band', fontsize=10)
            ax3.set_ylabel('Q1/Q4 Curvature Ratio', fontsize=10)
            ax3.set_title('Early/Late Curvature Ratio', 
                        fontsize=11, fontweight='bold')
            ax3.set_xticks(range(len(q1q4_curv_ratios)))
            ax3.set_xticklabels([f'B{i}' for i in bands_with_data])
            ax3.grid(True, alpha=0.3, axis='y')
        
        # Plot 5: Cross-band ratio statistics
        ax5 = fig.add_subplot(gs[1, 1])
        
        cross_band_stats = []
        labels = []
        
        for metric in ['Q1Q4_slope', 'Q2Q3_slope', 'Q1Q4_curvature']:
            key = f'concavity_cross_band_{metric}_ratio_mean'
            if key in concavity_features:
                cross_band_stats.append(concavity_features[key])
                labels.append(metric.replace('_', '\n'))
        
        if cross_band_stats:
            ax5.barh(labels, cross_band_stats, color=['#ff6b6b', '#4ecdc4', '#ffcc99', 'orange'], alpha=0.7)
            ax5.axvline(x=1.0, color='k', linestyle='--', linewidth=2, label='Ratio=1')
            ax5.set_xlabel('Mean Ratio (across bands)', fontsize=10)
            ax5.set_title('Cross-Band Ratio Averages', 
                        fontsize=11, fontweight='bold')
            ax5.legend(fontsize=9)
            ax5.grid(True, alpha=0.3, axis='x')
        
        # Plot 6: Inflection points per band
        ax6 = fig.add_subplot(gs[1, 2])
        
        n_inflections = []
        for band_idx in range(n_bands):
            key = f'band_{band_idx}_n_inflection_points'
            if key in concavity_features:
                n_inflections.append(concavity_features[key])
            else:
                n_inflections.append(0)
        
        ax6.bar(range(n_bands), n_inflections, color='purple', alpha=0.7)
        ax6.set_xlabel('Band', fontsize=10)
        ax6.set_ylabel('Inflection Points', fontsize=10)
        ax6.set_title('Inflection Point Count', fontsize=11, fontweight='bold')
        ax6.set_xticks(range(n_bands))
        ax6.set_xticklabels([f'B{i}' for i in range(n_bands)])
        ax6.grid(True, alpha=0.3, axis='y')
        plt.suptitle('Concavity Feature Summary (Ratio-Based Analysis)',
                    fontsize=15, fontweight='bold', y=0.995)
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            # print(f"Saved concavity summary to {save_path}")
        
        # plt.show()


    def generate_all_visualizations(self,
                                    signal_matrix: np.ndarray,
                                    concavity_features: Dict,
                                    band_candidates: List[List[ExponentialCandidate]],
                                    consensus_segment: Tuple[int, int],
                                    voting_info: Dict,
                                    output_dir: str = "output/concavity_visualizations"):  # CAMBIO AQUÍ
        """
        Generate all visualization plots and save to directory.
        
        Args:
            signal_matrix: Multi-band signal (n_bands, n_samples)
            concavity_features: Extracted concavity features  # CAMBIO AQUÍ
            band_candidates: List of candidates per band
            consensus_segment: Consensus segment indices
            voting_info: Voting information
            output_dir: Directory to save plots
        """
        from pathlib import Path
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # print(f"\nGenerating all concavity visualizations...")
        # print(f"Output directory: {output_path}")
        
        n_bands = signal_matrix.shape[0]
        
        # 1. Exponential detection (first 3 bands only)
        for band_idx in range(min(3, n_bands)):
            if band_candidates[band_idx]:
                self.visualize_exponential_detection(
                    signal=signal_matrix[band_idx, :],
                    candidates=band_candidates[band_idx],
                    band_idx=band_idx,
                    save_path=str(output_path / f"exponential_detection_band_{band_idx}.png")
                )
        
        # 2. Multi-band voting
        self.visualize_multiband_voting(
            signal_matrix=signal_matrix,
            band_candidates=band_candidates,
            consensus_segment=consensus_segment,
            voting_info=voting_info,
            save_path=str(output_path / "multiband_voting.png")
        )
        
        # 3. Derivative analysis with ratios (first 3 bands)
        for band_idx in range(min(3, n_bands)):
            self.visualize_derivatives_analysis(
                signal=signal_matrix[band_idx, :],
                segment=consensus_segment,
                band_idx=band_idx,
                save_path=str(output_path / f"derivatives_ratios_band_{band_idx}.png")
            )
        
        # 4. Concavity summary with ratios
        self.visualize_concavity_summary(
            signal_matrix=signal_matrix,
            concavity_features=concavity_features,
            consensus_segment=consensus_segment,
            save_path=str(output_path / "concavity_ratio_summary.png")
        )
        
        # print(f"✅ All visualizations saved to {output_path}")