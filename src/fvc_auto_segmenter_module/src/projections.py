import numpy as np

def apply_optimum_projection(dyn, g_est, component=2):
    """
    Projects dynamic acceleration onto a horizontal axis (perpendicular to gravity)
    aligned with a specific sensor axis, compensating for postural changes in real-time.
    
    Parameters:
    -----------
    dyn       : np.ndarray (N, 3) - Dynamic acceleration (gravity-removed).
    g_est     : np.ndarray (N, 3) - Estimated gravity vector for each sample.
    component : int (0, 1, or 2)  - Sensor axis to project (0=X, 1=Y, 2=Z).
    
    Returns:
    --------
    d_perp : np.ndarray (N,) - Stabilized perpendicular acceleration.
    """
    # 1. Define the theoretical sensor axis based on 'component'
    # Creates a unit vector like [1, 0, 0], [0, 1, 0], or [0, 0, 1]
    target_axis = np.zeros(3)
    target_axis[component] = 1.0

    # 2. Calculate squared magnitude of gravity for normalization
    mag_g2 = np.sum(g_est**2, axis=1, keepdims=True)
    
    # Avoid division by zero
    mag_g2 = np.where(mag_g2 < 1e-6, 1.0, mag_g2)

    # 3. Find the component of the target axis that is parallel to gravity
    # Row-wise dot product between target_axis and g_est
    dot_target_g = np.sum(target_axis * g_est, axis=1, keepdims=True)
    proj_g_target = (dot_target_g / mag_g2) * g_est

    # 4. The "Forward" axis is the part of the target axis that is NOT vertical
    fwd = target_axis - proj_g_target
    
    # 5. Normalize the Forward axis to get a unit vector
    mag_fwd = np.linalg.norm(fwd, axis=1, keepdims=True)
    
    # Mask for edge cases: if the chosen axis aligns perfectly with gravity
    is_flat_mask = (mag_fwd < 0.1).flatten()
    
    # Prevent division by zero during normalization
    mag_fwd_safe = np.where(mag_fwd < 1e-6, 1.0, mag_fwd)
    u_fwd = fwd / mag_fwd_safe

    # 6. Project the dynamic acceleration onto this new stabilized axis
    d_perp = np.sum(dyn * u_fwd, axis=1)

    # 7. Fallback: If tilted too far, default to the raw component axis
    d_perp[is_flat_mask] = dyn[is_flat_mask, component]

    return d_perp