"""Graficas de revision manual (Nivel 3 de validation.md) — SEPARADAS del
generador (`generate_fixture.py`). Reproduce el paso 6 de
`to-integrate/main.py` (L101-205) como funcion reusable, no como script que
corre solo al importar el modulo.

No se llama automaticamente desde `generate_fixture.py` ni desde este
archivo al ejecutarlo como script sin argumentos explicitos: la revision
visual manual es responsabilidad del Grupo 3, no de este.
"""
import numpy as np
import matplotlib.pyplot as plt


def plot_fixture_results(global_json_response, raw_signals, title=None):
    """Dibuja las 5 graficas de `to-integrate/main.py` (spectrogram, acc
    crudo, respiratory movement, breath-phase map, breathing rate) para un
    `global_json_response` + `raw_signals` generados por
    `generate_fixture.generate_global_json_response`.
    """
    t = raw_signals["t"]
    internal_mic = raw_signals["internal_mic"]
    acc = raw_signals["acc"]
    fs = raw_signals["fs"]

    resp = global_json_response["response"]
    z_perp = resp["respiratory_movement"]
    p1_s, p2_s = resp["exhalation_segment_seconds"]
    bpr = resp["breath_phase_report"]

    acc_t = np.arange(len(acc)) / fs

    fig, (ax_spec, ax_acc, ax_zperp, ax_map, ax_rate) = plt.subplots(5, 1, figsize=(10, 20))
    if title:
        fig.suptitle(title)

    # Panel 1 - internal mic spectrogram (raw data, not part of global_json_response)
    B_mic = internal_mic.shape[1]
    ax_spec.imshow(internal_mic.T, aspect="auto", origin="lower",
                    extent=(0, t[-1], -0.5, B_mic - 0.5),
                    interpolation="nearest", cmap="jet")
    ax_spec.axvspan(p1_s, p2_s, color="0.3", alpha=0.15, zorder=1)
    ax_spec.axvline(p1_s, color="k", ls="--", lw=1.2, zorder=2)
    ax_spec.axvline(p2_s, color="k", ls="--", lw=1.2, zorder=2)
    ax_spec.set_title("internal mic spectrogram")
    ax_spec.set_xlabel("time (s)")
    ax_spec.set_ylabel("acoustic bin")

    # Panel 2 - raw 3-axis accelerometry
    for i, (axis_label, color) in enumerate(zip("xyz", ("#1f77b4", "#ff7f0e", "#2ca02c"))):
        ax_acc.plot(acc_t, acc[:, i], lw=0.8, color=color, label=axis_label)
    ax_acc.axvspan(p1_s, p2_s, color="0.3", alpha=0.15, zorder=1)
    ax_acc.axvline(p1_s, color="k", ls="--", lw=1.2, zorder=2)
    ax_acc.axvline(p2_s, color="k", ls="--", lw=1.2, zorder=2)
    ax_acc.set_title("raw accelerometry (3 axes)")
    ax_acc.set_xlabel("time (s)")
    ax_acc.set_ylabel("acc (g)")
    ax_acc.legend(loc="upper right", fontsize=8)

    # Panel 3 - z_perpendicular (respiratory movement reconstructed from smoothed accelerometry)
    ax_zperp.plot(acc_t, z_perp, lw=1.0, color="#34495e")
    ax_zperp.axvspan(p1_s, p2_s, color="0.3", alpha=0.15, zorder=1)
    ax_zperp.axvline(p1_s, color="k", ls="--", lw=1.2, zorder=2)
    ax_zperp.axvline(p2_s, color="k", ls="--", lw=1.2, zorder=2)
    ax_zperp.set_title("respiratory movement (z_perpendicular)")
    ax_zperp.set_xlabel("time (s)")
    ax_zperp.set_ylabel("acc (g)")

    # Panel 4 - breath-phase map (acoustic bin x % of respiratory cycle)
    bp_map = bpr["breath_phase_map"]
    phase_regions = bpr["phase_regions"]
    if bp_map is not None:
        pr = np.array(bp_map["matrix"])
        Bm = bp_map["n_acoustic_bins"]
        top = Bm - 0.5
        outer_lo, outer_hi = top + 1.4, top + 2.6
        ax_map.set_ylim(-0.5, float(Bm))

        ax_map.imshow(pr, aspect="auto", origin="lower",
                      extent=(0, 100, -0.5, top),
                      interpolation="nearest", cmap="jet")

        if phase_regions is not None:
            trans_pct = phase_regions["inhalation_pct"][1]
            inh_color, exh_color = "#9467bd", "#2ca02c"
            ax_map.add_patch(plt.Rectangle((0, outer_lo), trans_pct, outer_hi - outer_lo,
                                            color=inh_color, alpha=0.4, clip_on=False, zorder=7))
            ax_map.add_patch(plt.Rectangle((trans_pct, outer_lo), 100 - trans_pct, outer_hi - outer_lo,
                                            color=exh_color, alpha=0.4, clip_on=False, zorder=7))
            ax_map.text(trans_pct / 2, (outer_lo + outer_hi) / 2, "inhalation", fontsize=10,
                        ha="center", va="center", color="white", fontweight="bold", zorder=8)
            ax_map.text((trans_pct + 100) / 2, (outer_lo + outer_hi) / 2, "exhalation", fontsize=10,
                        ha="center", va="center", color="white", fontweight="bold", zorder=8)
            ax_map.plot([trans_pct, trans_pct], [-0.5, outer_hi + 0.3], color="k",
                        ls=":", lw=2.6, alpha=0.9, clip_on=False, zorder=9)
            ax_map.text(trans_pct, outer_hi + 0.35, f"{trans_pct:.0f}% — inhale↔exhale switch",
                        fontsize=8, color="k", ha="center", va="bottom", fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="0.3", alpha=0.9), zorder=9)
        ax_map.set_title("breath-phase map", fontsize=10, pad=95)
    else:
        ax_map.set_title("breath-phase map — no mic signal provided", fontsize=10)
    ax_map.set_xlabel("% of respiratory cycle")
    ax_map.set_ylabel("acoustic bin")

    # Panel 5 - breathing rate (per-breath, from accel), over time
    t_bpr = np.array(bpr["time_s"])
    f_inst = np.array(bpr["f_inst_hz"])
    filtered_bpm = np.array(bpr["breath_rate_bpm"]["filtered_bpm"])
    mean_bpm = bpr["breath_rate_bpm"]["mean"]
    peaks_time_s = np.array(bpr["peaks"]["time_s"])
    fallback = bpr["fallback_constant_freq"]

    ax_rate.plot(t_bpr, f_inst * 60, color="#aaa", lw=0.8, drawstyle="steps-post", zorder=2)
    if len(filtered_bpm) >= 1:
        mid_t = (peaks_time_s[:-1] + peaks_time_s[1:]) / 2
        ax_rate.plot(mid_t, filtered_bpm, color="#1f4e8c", lw=2.2, zorder=3)
    if mean_bpm is not None:
        ax_rate.axhline(mean_bpm, color="#d62728", lw=1.5, ls="--", zorder=1)
        ax_rate.text(t_bpr[-1], mean_bpm, f"  {mean_bpm:.1f}", color="#d62728",
                     fontsize=9, fontweight="bold", ha="left", va="center", clip_on=False, zorder=5)
    ax_rate.set_title("Breathing rate" + ("  [fallback: FFT-constant phase, <3 peaks]" if fallback else ""),
                       fontsize=10)
    ax_rate.set_ylabel("breaths/min")
    ax_rate.set_xlabel("time (s)")
    ax_rate.set_xlim(t_bpr[0], t_bpr[-1])

    fig.tight_layout()
    return fig
