"""
Test manual de `review_resting_quality_light` con 4 señales sintéticas de
reposo (acelerómetro, proyección perpendicular ya filtrada en banda
respiratoria) de calidad decreciente: excelente, buena, regular y mala.

Para cada señal:
  - se evalúa con `review_resting_quality_light`
  - se imprime el resultado (score global + sub-scores) en consola
  - se guarda un PNG con la señal en el dominio del tiempo y los
    resultados superpuestos, en test_outputs/

Uso:
    python test_review_resting_quality_light.py
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT))

from src.quality.review_resting_quality_light import review_resting_quality_light

OUTPUT_DIR = Path(__file__).resolve().parent / "test_outputs"

FS = 50.0          # Hz, típico de acelerómetro en este proyecto
DURATION_S = 30.0  # segmento de reposo
T = np.arange(0, DURATION_S, 1 / FS)


def signal_excelente():
    """Respiración limpia y estable: ~16 rpm, ruido mínimo."""
    rng = np.random.default_rng(10)
    return 1.0 * np.sin(2 * np.pi * 0.25 * T) + rng.normal(0, 0.03, T.size)


def signal_buena():
    """Respiración real y estable, pero con ruido de sensor considerable."""
    rng = np.random.default_rng(11)
    return 0.9 * np.sin(2 * np.pi * 0.22 * T) + rng.normal(0, 1.0, T.size)


def signal_regular():
    """Respiración presente pero con SNR degradado (más ruido de fondo)."""
    rng = np.random.default_rng(12)
    return 0.7 * np.sin(2 * np.pi * 0.22 * T) + rng.normal(0, 2.0, T.size)


def signal_mala():
    """Sin patrón respiratorio identificable: ruido de fondo + artefactos
    de movimiento (mal contacto del sensor / paciente inquieto)."""
    rng = np.random.default_rng(13)
    n = T.size
    x = rng.normal(0, 0.4, n)
    for center in (int(0.2 * n), int(0.5 * n), int(0.8 * n)):
        w = 60
        x[center - w:center + w] += rng.normal(0, 1.5, 2 * w)
    return x


TEST_CASES = [
    ("excelente", signal_excelente),
    ("buena", signal_buena),
    ("regular", signal_regular),
    ("mala", signal_mala),
]


def plot_result(name, x, result, out_path):
    d = result["details"]
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(T, x, linewidth=0.8, color="tab:blue")
    ax.set_title(f"Calidad esperada: {name}  |  score = {result['score']:.3f}")
    ax.set_xlabel("Tiempo [s]")
    ax.set_ylabel("Amplitud")

    if "error" in d:
        summary = f"error: {d['error']}"
    else:
        summary = (
            f"snr        = {d['snr']['score']:.3f}  ({d['snr']['snr_db']} dB, "
            f"f_dom = {d['snr']['f_dominant_bpm']} rpm)\n"
            f"stability  = {d['stability']['score']:.3f}  "
            f"(cv_freq={d['stability']['cv_freq']}, cv_dr={d['stability']['cv_dynamic_range']})\n"
            f"cycles     = {d['cycles']['score']:.3f}  "
            f"(n_peaks={d['cycles']['n_cycles_peaks']})"
        )

    ax.text(
        0.01, 0.02, summary,
        transform=ax.transAxes,
        fontsize=9, family="monospace",
        va="bottom", ha="left",
        bbox=dict(boxstyle="round", facecolor="white", alpha=0.85),
    )

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"{'caso':<10} {'score':>7} {'snr':>7} {'stability':>10} {'cycles':>8}")
    for name, generator in TEST_CASES:
        x = generator()
        result = review_resting_quality_light(x, FS)
        d = result["details"]

        snr_s = d.get("snr", {}).get("score", float("nan"))
        stab_s = d.get("stability", {}).get("score", float("nan"))
        cyc_s = d.get("cycles", {}).get("score", float("nan"))
        print(f"{name:<10} {result['score']:>7.3f} {snr_s:>7.3f} {stab_s:>10.3f} {cyc_s:>8.3f}")

        out_path = OUTPUT_DIR / f"{name}.png"
        plot_result(name, x, result, out_path)
        print(f"  -> {out_path}")


if __name__ == "__main__":
    main()
