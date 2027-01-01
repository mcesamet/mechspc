"""Free decay of a sine temperature mode on an annulus with isothermal ends."""
import json
from math import exp, fsum, isfinite, log2, pi, sin

from transport_reference import solve

LENGTH = 0.02
AREA = pi * (0.030**2 - 0.024**2) / 4
K, RHO, CP = 100.0, 2700.0, 900.0
ALPHA = K / (RHO * CP)
AMPLITUDE, DURATION = 10.0, 1.0


def decay(cells, steps):
    if type(cells) is not int or type(steps) is not int or not (4 <= cells <= 512 and 2 <= steps <= 1024):
        raise ValueError("Unsupported refinement")
    dx, dt = LENGTH / cells, DURATION / steps
    capacity = RHO * CP * AREA * dx
    g = K * AREA / dx
    faces = [2*g] + [g] * (cells-1) + [2*g]
    initial = [AMPLITUDE * sin(pi * (i + 0.5) / cells) for i in range(cells)]
    old = initial
    outflow, residuals = [], []
    for _ in range(steps):
        new, residual = solve(faces, [capacity / dt * v for v in old], storage=capacity/dt)
        if not (0 <= min(new) and max(new) < max(old) and all(map(isfinite, new))):
            raise ArithmeticError("Free decay violates the discrete maximum principle")
        outflow.append(2*g * (new[0] + new[-1]) * dt)
        residuals.append(residual)
        old = new
    imbalance = capacity * fsum(a-b for a, b in zip(initial, old)) - fsum(outflow)
    if max(residuals) > 1e-8 or abs(imbalance) > 1e-8:
        raise ArithmeticError("Unbalanced energy or unresolved linear system")

    # The sampled sine is also an eigenvector of the half-cell boundary stencil.
    rate = ALPHA * (pi/LENGTH)**2
    discrete_rate = 4 * ALPHA * (sin(pi / (2*cells))/dx)**2
    exact = exp(-rate * DURATION)
    semidiscrete = exp(-discrete_rate * DURATION)
    factor = (1 + dt * discrete_rate)**(-steps)
    scheme_error = max(abs(value - start * factor) for value, start in zip(old, initial))
    if scheme_error > 1e-9:
        raise ArithmeticError("Modal amplification disagrees with the recurrence")
    return dict(cells=cells, steps=steps, dx_m=dx, dt_s=dt, heat_lost_J=fsum(outflow),
                energy_imbalance_J=imbalance, max_row_residual_W=max(residuals),
                max_scheme_error_K=scheme_error, continuum_amplitude_K=AMPLITUDE*exact,
                spatial_error_K=AMPLITUDE*abs(semidiscrete-exact),
                temporal_error_K=max(abs(a-b*semidiscrete) for a, b in zip(old, initial)),
                max_total_error_K=max(abs(a-b*exact) for a, b in zip(old, initial)))


def study():
    space, time = [], []
    for n in (8, 16, 32, 64, 128, 256):
        space.append(decay(n, 64))
        time.append(decay(64, n))
    for rows, key, target in ((space, "spatial_error_K", 2), (time, "temporal_error_K", 1)):
        for coarse, fine in zip(rows, rows[1:]):
            fine["order"] = log2(coarse[key] / fine[key])
            if not abs(fine["order"] - target) < 0.1:
                raise ArithmeticError(f"Lost order in {key}")
    return dict(format="mechspc.transient-reference/1", synthetic=True, physical_validation=False,
                length_m=LENGTH, area_m2=AREA, k_W_mK=K, rho_kg_m3=RHO, cp_J_kgK=CP,
                duration_s=DURATION, initial_amplitude_K=AMPLITUDE, space=space, time=time)


if __name__ == "__main__":
    print(json.dumps(study(), allow_nan=False))
