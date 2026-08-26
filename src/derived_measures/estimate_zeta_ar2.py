import numpy as np
from statsmodels.regression.linear_model import yule_walker
from numpy.polynomial import Polynomial

def estimate_zeta_ar2(signal: np.ndarray, fs: float = 10.0):
    """
    Estimate the damping ratio ζ of a time series via an AR(2) model.

    Parameters
    ----------
    signal : array-like
        One-dimensional time series data.
    fs : float
        Sampling frequency in Hz (default: 10.0 Hz)

    Returns
    -------
    phi1, phi2 : float
        Estimated AR coefficients.
    roots : ndarray
        Roots of the AR(2) characteristic polynomial.
    zetas : list of float
        Damping ratios ζ_i corresponding to each pole.
    wn : list of float
        Natural frequencies ω_n in rad/s.

    Notes
    -----
    The methodology follows the discrete-to-continuous pole mapping:
    1. AR(2) roots z_i from characteristic equation
    2. Discrete poles p_i = 1/z_i
    3. Continuous poles s_i = ln(p_i) * fs
    4. Natural frequency ω_n = |s_i|
    5. Damping ratio ζ = -Re(s_i) / |s_i|
    """
    # 1. Estimate AR(2) coefficients via Yule–Walker
    phi, _ = yule_walker(signal, order=2)
    phi1, phi2 = phi

    # 2. Compute roots of 1 - φ₁ z⁻¹ - φ₂ z⁻² = 0
    roots = Polynomial([1, -phi1, -phi2]).roots()
    is_complex = int(np.any(np.iscomplex(roots)))

    # 2.1 Process roots
    processed_roots = np.where(
        np.isreal(roots),
        np.real(roots),
        np.sign(np.real(roots)) * np.abs(roots)
    )

    # 3–5. Invert, map to s-plane, and compute ζ and ω_n
    zetas = []
    wn = []
    for z in roots:
        if np.abs(z) > 1e-10:  # Evitar división por cero
            p = 1.0 / z
            # Incluir frecuencia de muestreo en el mapeo
            s = np.log(p + 0j) * fs
            omega_n = np.abs(s)
            if omega_n > 0:  # Evitar división por cero
                zeta = -s.real / omega_n
            else:
                zeta = np.nan
                omega_n = np.nan
            zetas.append(zeta)
            wn.append(omega_n)
        else:
            zetas.append(np.nan)
            wn.append(np.nan)

    output = {
        "AR_Phi1V0": phi1,
        "AR_Phi2V0": phi2,
        "AR_Root1V0": processed_roots[0],
        "AR_Root2V0": processed_roots[1],
        "AR_Zeta1V0": zetas[0],
        "AR_Zeta2V0": zetas[1],
        "AR_Fn1V0": wn[0]/(2*np.pi),
        "AR_Fn2V0": wn[1]/(2*np.pi),
        "AR_RootIsComplexV0": is_complex,
    }
    return output