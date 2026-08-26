# FVC Segment Extractor from Acceleration

This repository provides a high-performance, physics-informed pipeline for extracting **Forced Vital Capacity (FVC)** segments from 3-axis accelerometer data. It uses gravity-stabilized projection, spectral entropy for quality control, and synchronized moving statistics to identify respiratory maneuvers in clinical and field settings.

---

## 🚀 Key Features

* **Gravity Stabilization**: Projects 3D acceleration onto a horizontal "forward" axis, making the extraction invariant to patient tilt, slouching, or leaning.
* **Dynamic Axis Selection**: Automatically identifies the sensor axis ($X, Y,$ or $Z$) with the lowest spectral entropy (cleanest signal) to serve as the projection base.
* **Quality Gatekeeper**: Integrated `review_measurement_quality` module that uses **MANGO** (Multi-band Analysis for Normalized Gaussian-like Observations) to fit exponential decay models ($e^{-t/\tau}$) to the expiration phase.
* **Robust Segmentation**: Combines Moving Variance and Moving Dynamic Range envelopes to find precise start and end points of the respiratory effort.

---

## 📖 Parameter Reference

The main function `get_fvc_segment_from_acc` is highly parameterized to allow fine-tuning for different hardware or patient populations.

### 1. Signal Conditioning
| Parameter | Default | Description |
| :--- | :--- | :--- |
| `low_cutoff` | `0.01` | High-pass cutoff (Hz). Removes the constant gravity component and slow postural drifts. |
| `high_cutoff` | `3.0` | Low-pass cutoff (Hz). Eliminates high-frequency muscle jitter and sensor noise. |
| `fade_duration`| `5.0` | Seconds of exponential fade-in/out applied to the recording edges to stabilize SOS filters. |
| `savgol_win` | `11` | Window size for Savitzky-Golay smoothing (must be **odd**). Higher = smoother. |
| `savgol_poly` | `3` | Polynomial order for smoothing. **3** is recommended to preserve the sharp FVC onset. |

### 2. Segmentation Logic
| Parameter | Default | Description |
| :--- | :--- | :--- |
| `mov_win` | `10` | Samples used for moving variance/range calculation. |
| `mov_overlap` | `9` | Samples of overlap between windows. High overlap ensures sample-accurate boundary detection. |
| `min_dist_sec` | `4.0` | Minimum duration (seconds) required between the start and end of a detected maneuver. |
| `min_std_prc` | `0.8` | Peak sensitivity (0.0 to 1.0). Higher values reduce false positives from random movement. |
| `expand_secs` | `None` | Seconds to expand the final segment (e.g., `0.5` adds 500ms of baseline to both ends). |

---

## 🛡️ Quality Control & Validation

Before the segment is returned, the signal undergoes a two-stage validation via `review_measurement_quality`:

### Spectral Entropy (Noise Level)
Calculates the "chaos" of the signal in the frequency domain using the **Welch method**.
* **Low SE (< 0.6)**: Structured, rhythmic signal (likely valid breathing).
* **High SE (> 0.6)**: Chaotic noise (sensor rubbing, talking, or walking).

### Concavity Feature Extraction (MANGO)
Fits the signal to an exponential decay model ($e^{-t/\tau}$) which is the mathematical signature of a forced expiration.
* **Confidence %**: Measures agreement across axes and the $R^2$ fit of the exponential curve.
* **Acceptance**: A measurement is marked `is_optimal` only if **Confidence > 40%** and **Avg SE < 0.6**.

---

## 💻 Usage Examples

### Example 1: Standard Clinical Test
Best for controlled environments with a stationary patient.

```python
from src.get_fvc_segment_from_acc import get_fvc_segment_from_acc
from src.load_decode_bin import load_decode_bin

import numpy as np
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter
from mpl_toolkits.axes_grid1 import make_axes_locatable

bin_file = "data/FVC_bin_testing/rl_meas_dsp_20260317_154559_3f87_1.bin"

t, internal_mic, external_mic, acc, temp, fs = load_decode_bin(bin_file)
f = np.arange(internal_mic.shape[1])
acc = acc / 16384

smoothed_mic = gaussian_filter(internal_mic.T, sigma=0.5)

# Detección de segmento
p1, p2, projected_acc, quality  = get_fvc_segment_from_acc(
    normalized_acc=acc, 
    fs=fs, 
    expand_secs=1, 
    verbose=False, 
    plot=True
)

is_optimal, stats, best_axis = quality
t_start, t_end = p1 / fs, p2 / fs

# ----------------------------------------------
# PLOT AND RESULTS
# ----------------------------------------------
# --- IMPROVED QUALITY ASSESSMENT REPORT ---
print("\n" + "="*60)
print(f"{'QUALITY ASSESSMENT RESULTS':^60}")
print("="*60)

# Status Header
status_icon = "✅ OPTIMAL" if is_optimal else "❌ REJECTED"
print(f"OVERALL STATUS: {status_icon}")
print(f"Best Sensor Axis: {['X', 'Y', 'Z'][best_axis]}")
print(f"FVC Segment: {t_start:.2f}s to {t_end:.2f}s (Duration: {t_end-t_start:.2f}s)")
print("-" * 60)

# Detailed Metrics Table
print(f"{'Metric':<30} | {'Value':<15} | {'Status'}")
print("-" * 60)

print(f"{'Avg Spectral Entropy (Noise)':<30} | {stats.get('avg_spectral_entropy', 0):<15.3f}")
print(f"{'X Spectral Entropy':<30} | {stats.get('spectral_entropy_x', 0):<15.3f}")
print(f"{'Y Spectral Entropy':<30} | {stats.get('spectral_entropy_y', 0):<15.3f}")
print(f"{'Z Spectral Entropy':<30} | {stats.get('spectral_entropy_z', 0):<15.3f}")
print(f"{'Selected projection axis':<30} | {stats.get('spectral_entropy_z', 0):<15.3f}")
print(f"{'Detection Confidence':<30} | {stats.get('confidence_percentage', 0):<14.1f}%")
print(f"{'Concavity Fit (R²)':<30} | {stats.get('confidence_mean_r2', 0):<15.3f}")

print("="*60)

if not is_optimal:
    print("⚠️  ADVISORY: Signal noise is high or respiratory effort was not clear.")
    print("   Check sensor attachment or ensure the patient performed a full FVC.")
print("="*60 + "\n")
# ----------------------------------------------
# ----------------------------------------------

# 2. PLOT
fig, ax = plt.subplots(3, 1, figsize=(12, 10), sharex=True)
segment_color = "#2e87cc"

# --- Función para alinear ejes creando "huecos" para el colorbar ---
def align_colorbar_space(axis, is_last=False, pcm=None):
    divider = make_axes_locatable(axis)
    cax = divider.append_axes("right", size="2%", pad=0.1)
    if is_last and pcm:
        fig.colorbar(pcm, cax=cax, label='dB')
    else:
        cax.axis('off')

# --- Dibujar datos ---
acc_labels = 'xyz'
[ax[0].plot(t, acc[1:,acc_i], lw=1.5, alpha=0.6, label=f'Axis {acc_labels[acc_i]}') for acc_i in range(acc.shape[1])]
ax[0].set_ylabel('Acc (g)')
ax[0].legend()
align_colorbar_space(ax[0])

[ax[1].plot(t, internal_mic[:,band_i], lw=1.5, label=f'Band {band_i}') for band_i in range(internal_mic.shape[1])]
ax[1].set_ylabel('Mic Amplitude')
ax[1].legend()
align_colorbar_space(ax[1])

projected_acc /= projected_acc.max()

pcm = ax[2].pcolormesh(t, f, smoothed_mic, cmap='jet', vmin=-89, vmax=-9, shading='gouraud')
ax[2].plot(t, 4 + projected_acc[1:], lw=2, color='black', label='Projected Acc Signal')
ax[2].set_ylabel('Freq Index')
ax[2].set_xlabel('Time (s)')
ax[2].legend()
align_colorbar_space(ax[2], is_last=True, pcm=pcm) # Alinea ax[2] y pone el colorbar real

for a in ax:
    a.axvspan(t_start, t_end, color=segment_color, alpha=0.15)
    a.axvline(t_start, color=segment_color, linestyle='--', lw=2)
    a.axvline(t_end, color=segment_color, linestyle='--', lw=2)
    a.grid(True, alpha=0.3, linestyle=':')

plt.tight_layout()
plt.show()
```