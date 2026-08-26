"""
One-time export: pull ONE decoded recording out of RESTING_shift1.pkl and save
it as a small, self-contained sample_recording.pkl that this project can load
with zero dependency on the original multi-patient pkl or on Met_Rest_*.py.

Not needed to USE breath_phase_app — sample_recording.pkl is already checked
in. Only re-run this if you want a different example recording.
"""
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code"))
import Met_Rest_phaselocked as PL  # noqa: E402  (only needed to REGENERATE the sample)


def main():
    src = Path(__file__).resolve().parents[2] / "data" / "RESTING_shift1.pkl"
    data = PL.MetData(str(src))
    # Picked by scanning all 903 recordings in RESTING_shift1.pkl for the
    # highest-quality respiratory signal (breath_phase_core.build_cycle_mask
    # "valid_cycles" stats): frac_valid_time=0.98 (highest), PCA reference
    # stability=0.997 (near-perfect, stationary mixing across the record),
    # spectral concentration=0.127 (2-3x cleaner/narrower-band than most
    # other recordings, which cluster around 0.04-0.06).
    p, w, d = "REM02010", 14, 4
    mic, acc, fs, _ = data.get(p, w, d)

    out = {"acc": acc, "mic": mic, "fs": fs,
           "source": f"RESTING_shift1.pkl · {p} · week {w} · day {d}"}
    dst = Path(__file__).with_name("sample_recording.pkl")
    with open(dst, "wb") as fh:
        pickle.dump(out, fh)
    print(f"saved {dst}  (acc {acc.shape}, mic {mic.shape}, fs={fs})")


if __name__ == "__main__":
    main()