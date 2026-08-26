from src.PostEmdResidualActivity2 import PostEmdResidualActivity2
from src.EntropyProfile import EntropyProfile
from src.concavity_feature_extractor import ConcavityFeatureExtractor
import src.derived_measures as dm
from src.fvc_auto_segmenter_module.src.get_fvc_segment_from_acc import get_fvc_segment_from_acc, FVCSegmentTooShortError
from src.fvc_auto_segmenter_module.src.review_measurement_quality import MangoConsensusNotFoundError
from src.segmenter import segmenter
import numpy as np

def extract_fvc_features(internal_mic, acc, fs, segm=()):
    try:
        # 2. FVC Auto Segmenter
        # acc = acc / 16384 # g

        if not segm:
            if fs < 10:
                high_cutoff = 2.4
            else:
                high_cutoff = 3.0
            p1, p2, projected_acc, quality = get_fvc_segment_from_acc(acc, fs=fs, expand_secs=None, high_cutoff=high_cutoff, plot=False)
            is_optimal, stats, best_axis = quality
        else:
            p1, p2 = segm

        splits = {'FastExhale':  [p1, p2]}
        print(splits)
        segments = segmenter(acoustic_matrix=internal_mic, fs=fs, splits=splits)

        current_segment_name = 'FastExhale'
        current_segment = segments[current_segment_name]

        # 3. Feature Extractor for FVC Maneuver
        temp_derived_measures = {}

        print(50*'=')
        print(f'⚙️ Extracting Derived Measures | {current_segment_name}')
        print(50*'=')

        # Segment Duration
        print(f'Extracting Segment Duration...')
        segment_duration = np.abs(p2 - p1) / fs
        print(f"   ⏱️ Segment duration: {segment_duration:.2f} seconds")

        temp_derived_measures.update({
            'FVC_segment_duration_p2': segment_duration
        })

        print(f'Extracting Exponential Decay and ZeroCrossings...')
        for b, signal_band in enumerate(current_segment.T):
            exp_decay = dm.exponential_decay(signal=signal_band)
            exp_decay = {f"FVC_mic0_raw_{current_segment_name}_{key}_b{b}": value for key, value in exp_decay.items()}
            temp_derived_measures.update(exp_decay)

        print(f'Extracting Avg Speed...')
        for b, signal_band in enumerate(current_segment.T):
            avg_speed = dm.average_speed(signal=signal_band, fs=fs)
            avg_speed = {f"FVC_mic0_raw_{current_segment_name}_{key}_b{b}": value for key, value in avg_speed.items()}
            temp_derived_measures.update(avg_speed)

        print(f'Extracting dtw distance...')
        for b1, signal_band_1 in enumerate(current_segment.T):
            for b2, signal_band_2 in enumerate(current_segment.T):
                if b1 != b2:
                    dtw_dis = dm.dtw_distance(signal_band_1, signal_band_2)
                    dtw_dis = {f"FVC_mic0_raw_{current_segment_name}_{key}_b{b1}b{b2}": value for key, value in dtw_dis.items()}
                    temp_derived_measures.update(dtw_dis)

        print(f'Extracting Robust Range...')
        for b, signal_band in enumerate(current_segment.T):
            robust_ran = dm.robust_range(signal_band)
            robust_ran = {f"FVC_mic0_raw_{current_segment_name}_{key}_b{b}": value for key, value in robust_ran.items()}
            temp_derived_measures.update(robust_ran)
            
        print(25*'-')
        print(f'🍐 Extracting PERA features')

        print(f'---- Extracting mode LOW')
        pera = PostEmdResidualActivity2(mode='lf')
        pera_dm = pera.extract_features(current_segment)
        pera_dm = {f"FVC_mic0_raw_{current_segment_name}_{key}": value for key, value in pera_dm.items()}
        temp_derived_measures.update(pera_dm)

        print(f'---- Extracting mode HIGH')
        pera = PostEmdResidualActivity2(mode='hf')
        pera_dm = pera.extract_features(current_segment)
        pera_dm = {f"FVC_mic0_raw_{current_segment_name}_{key}": value for key, value in pera_dm.items()}
        temp_derived_measures.update(pera_dm)

        print(f'🍐✅ PERA features ADDED')
        print(25*'-')

        print(25*'-')
        print(f'🌪️ Extracting Entropy features')

        entropy_extractor = EntropyProfile(fs=fs) 
        entropy_dict = entropy_extractor.get_features(current_segment)
        entropy_dict = {f"FVC_mic0_raw_{current_segment_name}_{key}": value for key, value in entropy_dict.items()}
        temp_derived_measures.update(entropy_dict)

        print(f'🌪️✅ ENTROPY features ADDED')
        print(25*'-')

        print(25*'-')
        print(f'🥭 Extracting MANGO features')

        mango_extractor = ConcavityFeatureExtractor(
                resolution       = fs,
                voting_strategy  = 'weighted_overlap',
            )

        try:
            band_candidates = []

            for band_idx in range(current_segment.shape[1]):
                candidates = mango_extractor.detect_exponential_segment(
                    signal   = current_segment[:, band_idx],
                    band_idx = band_idx
                )
                band_candidates.append(candidates)

            consensus_segment, voting_info = mango_extractor.multi_band_voting(band_candidates)

            concavity_features = mango_extractor.extract_concavity_features_cross_band(
                signal_matrix    = current_segment.T,
                consensus_segment = consensus_segment,
                voting_info      = voting_info
            )
            concavity_features = {f"FVC_mic0_raw_{current_segment_name}_Mango_{key}": value for key, value in concavity_features.items()}

            confidence_metrics = mango_extractor.calculate_concavity_confidence(
                band_candidates   = band_candidates,
                consensus_segment = consensus_segment,
                voting_info       = voting_info
            )
            confidence_metrics = {f"FVC_mic0_raw_{current_segment_name}_Mango_{key}": value for key, value in confidence_metrics.items()}

            temp_derived_measures.update({**concavity_features, **confidence_metrics})

            print(f'🥭✅ MANGO features ADDED')
            print(25*'-')

        except Exception as e:
            print('🥭❌ Error while estimating mango')
            print(f"[ERROR][EXTRACT FEATURES][MANGO] Error estimating MANGO")
            print(25*'-')
            print(e)

        print(f"[SUCCESS][EXTRACT FEATURES] Success feature extraction.")
        return temp_derived_measures

    except FVCSegmentTooShortError:
        # No se traga -- debe propagarse distinguible hasta lambda_handler.py
        # (codigo 5012), no perderse en el except generico de abajo.
        raise

    except MangoConsensusNotFoundError:
        # No se traga -- debe propagarse distinguible hasta lambda_handler.py
        # (codigo 5013), no perderse en el except generico de abajo.
        raise

    except Exception as e:
        print(f"[ERROR][EXTRACT FEATURES] Error extracting features")
        print(e)
        return []