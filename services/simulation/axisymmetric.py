"""Radial and axial conduction benchmark with a closed-form temperature field."""

import json
import math
import sys

from thermal import MPI, LinearProblem, dolfinx, fem, mesh, np, positive, ufl


def level(a, b, length, k, power, n):
    domain = mesh.create_rectangle(
        MPI.COMM_SELF, [np.array([a, 0.0]), np.array([b, length])], [n, n]
    )
    space = fem.functionspace(domain, ("Lagrange", 2))
    u, v = ufl.TrialFunction(space), ufl.TestFunction(space)
    r, z = ufl.SpatialCoordinate(domain)
    gap = b - a
    radial = gap**2 - (r - a) ** 2
    axial = 4 * z * (length - z) / length**2
    # The cylindrical Jacobian cancels the 1/r term even at the axis.
    weighted_source = (4 * r - 2 * a) * axial + 8 * r * radial / length**2
    integral = 4 * b * gap * length / 3 + 8 * (2 * a * gap**3 / 3 + gap**4 / 4) / length
    scale = power / (2 * math.pi * k * integral)
    reference = scale * radial * axial
    peak = scale * gap**2
    ends = fem.locate_dofs_geometrical(
        space,
        lambda x: (
            (abs(x[0] - b) < gap * 1e-9)
            | (abs(x[1]) < length * 1e-9)
            | (abs(x[1] - length) < length * 1e-9)
        ),
    )
    problem = LinearProblem(
        k * r * ufl.inner(ufl.grad(u), ufl.grad(v)) * ufl.dx,
        k * scale * weighted_source * v * ufl.dx,
        bcs=[fem.dirichletbc(np.float64(0), ends, space)],
        petsc_options={
            "ksp_type": "preonly",
            "pc_type": "lu",
            "ksp_error_if_not_converged": True,
        },
    )
    field = problem.solve()

    def integrate(expr):
        return float(fem.assemble_scalar(fem.form(expr * ufl.dx)))

    integrated = 2 * math.pi * k * scale * integrate(weighted_source)
    if not math.isclose(integrated, power, rel_tol=1e-9):
        raise ArithmeticError("Power normalization mismatch")
    relative = math.sqrt(
        integrate(r * (field - reference) ** 2) / integrate(r * reference**2)
    )
    coords = space.tabulate_dof_coordinates()
    values = field.x.array
    return dict(
        divisions=n,
        relative_l2=relative,
        peak_k=float(max(values)),
        reference_peak_k=peak,
        integrated_w=integrated,
    ), np.column_stack((coords[:, 0], coords[:, 1], values)).tolist()


def simulate(payload, power):
    d = payload.get("design", payload)
    i = d["selected"]
    if type(i) != int or not 0 <= i < len(d["stocks"]):
        raise ValueError("Select a stock")
    s = d["stocks"][i]
    if not s.get("thermal") or s.get("curve"):
        raise ValueError("Provide a constant conductivity")
    k = positive(s["thermal"]["conductivity_w_mk"])
    length = positive(d["length_mm"]) / 1000
    b = positive(d["outer_mm"]) / 2000
    inner = d["inner_mm"]
    if type(inner) not in (int, float) or not 0 <= inner < d["outer_mm"]:
        raise ValueError("Invalid bore")
    a = inner / 2000
    if not 0.05 <= length / (b - a) <= 20:
        raise ValueError("Use an axial length between 0.05 and 20 wall thicknesses")
    levels = []
    for n in (8, 16, 32):
        item, nodes = level(a, b, length, k, positive(power), n)
        if levels and item["relative_l2"] >= levels[-1]["relative_l2"]:
            raise ArithmeticError("Field failed mesh convergence")
        levels.append(item)
    if not item["relative_l2"] < 0.002 or not math.isclose(
        item["peak_k"], item["reference_peak_k"], rel_tol=0.005
    ):
        raise ArithmeticError("Field failed reference check")
    lab = dict(
        format="mechspc.lab/1",
        kind="simulation",
        stock=s["name"],
        source=f"FEniCSx axisymmetric benchmark {power} W",
        samples=[dict(quantity="temperature_change", unit="K", value=item["peak_k"])],
    )
    return dict(
        model="axisymmetric-manufactured-1",
        dolfinx=dolfinx.__version__,
        heat_w=power,
        conductivity_w_mk=k,
        meshes=levels,
        nodes_r_m_z_m_rise_k=nodes,
        lab=lab,
    )


if __name__ == "__main__":
    json.dump(
        simulate(json.load(sys.stdin), float(sys.argv[1])), sys.stdout, allow_nan=False
    )
