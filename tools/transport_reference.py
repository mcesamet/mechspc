"""Reproducible steady finite-volume checks. Only built-in synthetic cases."""
import json
from math import fsum, isfinite, log2, pi
from platform import python_version


def solve(faces, source, *, storage=0.0):
    """Cell-centred diffusion with zero Dirichlet ends or a zero-area face.

    faces has n+1 conductances. A Dirichlet boundary is half a cell away.
    Use tridiagonal elimination and recompute the residual on the original rows.
    """
    n = len(source)
    if (n < 2 or len(faces) != n + 1 or not all(isfinite(x) and x > 0 for x in faces[1:])
            or not isfinite(faces[0]) or faces[0] < 0 or not all(map(isfinite, source))):
        raise ValueError("Invalid finite-volume system")
    if not isfinite(storage) or storage < 0:
        raise ValueError("Invalid storage conductance")
    rhs = source.copy()
    diagonal = [faces[i] + faces[i + 1] + storage for i in range(n)]
    for i in range(1, n):
        scale = faces[i] / diagonal[i - 1]
        diagonal[i] -= scale * faces[i]
        rhs[i] += scale * rhs[i - 1]
    x = [0.0] * n
    x[-1] = rhs[-1] / diagonal[-1]
    for i in range(n - 2, -1, -1):
        x[i] = (rhs[i] + faces[i + 1] * x[i + 1]) / diagonal[i]
    padded = [0.0, *x, 0.0]
    errors = [faces[i] * (v - padded[i]) + faces[i + 1] * (v - padded[i + 2]) + storage * v - source[i]
              for i, v in enumerate(x)]
    return x, max(map(abs, errors))


def pipe(n, flow):
    """Infer signed pressure drop from the integrated unit-pressure response."""
    radius, length, mu, density = 0.005, 2.0, 0.001, 1000.0
    if not isfinite(flow) or not 1e-10 <= abs(flow) <= 1e-5:
        raise ValueError("Flow outside this laminar reference case")
    dr = radius / n
    areas = [pi * dr**2 * (2 * i + 1) for i in range(n)]
    faces = [mu * 2 * pi * i * length for i in range(n + 1)]
    faces[-1] *= 2
    response, residual = solve(faces, areas)  # axial force for 1 Pa across the length
    dp = flow / fsum(u * area for u, area in zip(response, areas))
    velocity = [dp * u for u in response]
    integrated = fsum(u * a for u, a in zip(velocity, areas))
    analytic = 8 * mu * length * flow / (pi * radius**4)
    profile = [analytic * (radius**2 - ((i + 0.5) * dr)**2) / (4 * mu * length) for i in range(n)]
    return dict(cells=n, dr_m=dr, flow_m3_s=flow, radius_m=radius, length_m=length,
                viscosity_Pa_s=mu, density_kg_m3=density,
                reynolds=2 * density * abs(flow) / (pi * radius * mu),
                reference_drop_Pa=analytic, drop_Pa=dp, relative_error=abs(dp / analytic - 1),
                max_velocity_error_m_s=max(abs(a - b) for a, b in zip(velocity, profile)),
                mass_imbalance_kg_s=density * (integrated - flow),
                wall_force_imbalance_N=faces[-1] * velocity[-1] - dp * pi * radius**2,
                max_unit_response_residual_N=residual)


def solid(n, power=1.0):
    """One-dimensional annulus, uniform heat input, both ends at zero rise."""
    length, outer, bore, k = 0.02, 0.03, 0.024, 100.0
    if not isfinite(power) or not 0 < power <= 10:
        raise ValueError("Power outside this solid reference case")
    area, dx = pi * (outer**2 - bore**2) / 4, length / n
    g = k * area / dx
    temperatures, residual = solve([2*g] + [g] * (n-1) + [2*g], [power/n] * n)
    peak = power * length / (8 * k * area)
    mean = fsum(temperatures) / n
    left, right = 2*g*temperatures[0], 2*g*temperatures[-1]
    exact = [power * x * (length - x) / (2 * k * area * length)
             for x in ((i + 0.5) * dx for i in range(n))]
    return dict(cells=n, dx_m=dx, length_m=length, outer_m=outer, bore_m=bore,
                conductivity_W_mK=k, power_W=power, reference_peak_K=peak,
                reference_mean_K=2 * peak / 3, max_cell_rise_K=max(temperatures),
                mean_rise_K=mean, relative_error=abs(mean / (2 * peak / 3) - 1),
                max_temperature_error_K=max(abs(a-b) for a, b in zip(temperatures, exact)),
                left_W=left, right_W=right, energy_imbalance_W=left + right - power,
                max_cell_residual_W=residual)


def refinement(case):
    rows = [case(n) for n in (8, 16, 32, 64, 128, 256)]
    for coarse, fine in zip(rows, rows[1:]):
        fine["order"] = log2(coarse["relative_error"] / fine["relative_error"])
        if not 1.95 < fine["order"] < 2.05:
            raise ArithmeticError("Refinement lost second-order convergence")
    if rows[-1]["relative_error"] > 7e-5:
        raise ArithmeticError("Fine mesh error exceeds the synthetic regression limit")
    return rows


def study():
    result = dict(format="mechspc.transport-reference/1", synthetic=True, python=python_version(),
                  method="steady cell-centred finite volume, binary64 tridiagonal elimination",
                  pipe=refinement(lambda n: pipe(n, 5e-6)),
                  reverse=refinement(lambda n: pipe(n, -5e-6)), solid=refinement(solid))
    for row in result["pipe"] + result["reverse"]:
        if (abs(row["mass_imbalance_kg_s"]) > 1e-14 or abs(row["wall_force_imbalance_N"]) > 1e-12
                or row["max_unit_response_residual_N"] > 1e-14):
            raise ArithmeticError("Pipe balance or residual failed")
    for row in result["solid"]:
        if abs(row["energy_imbalance_W"]) > 1e-10 or row["max_cell_residual_W"] > 1e-10:
            raise ArithmeticError("Heat balance or residual failed")
    return result


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, allow_nan=False))
