"""One-dimensional steady axial conduction in a uniform part. SI internally."""

import json
import math
import sys

import dolfinx
from dolfinx import fem, mesh
from dolfinx.fem.petsc import LinearProblem
from mpi4py import MPI
import numpy as np
import ufl


def positive(number):
    if type(number) not in (int, float) or not 1e-9 <= number <= 1e8:
        raise ValueError("Expected a finite positive engineering input")
    return number


def solve(length, k, source, n):
    domain = mesh.create_interval(MPI.COMM_SELF, n, [0.0, length])
    V = fem.functionspace(domain, ("Lagrange", 1))
    u, v = ufl.TrialFunction(V), ufl.TestFunction(V)
    ends = fem.locate_dofs_geometrical(V, lambda x: (x[0] == 0) | (x[0] == length))
    if len(ends) != 2:
        raise ValueError("Expected two end faces")
    bc = fem.dirichletbc(np.float64(0), ends, V)
    problem = LinearProblem(
        k * ufl.inner(ufl.grad(u), ufl.grad(v)) * ufl.dx,
        source * v * ufl.dx,
        bcs=[bc],
        petsc_options={
            "ksp_type": "preonly",
            "pc_type": "lu",
            "ksp_error_if_not_converged": True,
        },
    )
    field = problem.solve()
    x = V.tabulate_dof_coordinates()[:, 0]
    order = x.argsort()
    return field.x.array[order].copy()


def simulate(payload, power):
    design = payload.get("design", payload)
    index = design["selected"]
    if type(index) != int or not 0 <= index < len(design["stocks"]):
        raise ValueError("Select a stock")
    stock = design["stocks"][index]
    length = positive(design["length_mm"]) / 1000
    outer = positive(design["outer_mm"]) / 1000
    bore = design["inner_mm"]
    if type(bore) not in (int, float) or not 0 <= bore < design["outer_mm"]:
        raise ValueError("Invalid bore")
    inner = bore / 1000
    area = math.pi * (outer - inner) * (outer + inner) / 4
    if not stock.get("thermal") or stock.get("curve"):
        raise ValueError("Provide a measured, constant thermal conductivity")
    k = positive(stock["thermal"]["conductivity_w_mk"])
    source = positive(power) / (area * length)
    peak = source * length**2 / (8 * k)
    levels = []
    for n in (8, 16, 32, 64):
        y = solve(length, k, source, n)
        mean = float((y[:-1] + y[1:]).mean() / 2)
        error = abs(mean - peak * 2 / 3)
        if not np.allclose(
            y / peak,
            4 * np.linspace(0, 1, n + 1) * np.linspace(1, 0, n + 1),
            rtol=1e-8,
            atol=1e-10,
        ):
            raise ArithmeticError("Nodal reference mismatch")
        if levels and not math.isclose(levels[-1]["error_k"] / error, 4, rel_tol=1e-4):
            raise ArithmeticError("Mesh convergence failed")
        levels.append(dict(cells=n, mean_rise_k=mean, error_k=error))
    return dict(
        model="fixed-ends-1",
        dolfinx=dolfinx.__version__,
        stock=stock["name"],
        length_m=length,
        area_m2=area,
        conductivity_w_mk=k,
        heat_w=power,
        peak_rise_k=float(max(y)),
        analytic_peak_k=peak,
        meshes=levels,
        rise_k=y.tolist(),
    )


if __name__ == "__main__":
    json.dump(
        simulate(json.load(sys.stdin), float(sys.argv[1])), sys.stdout, allow_nan=False
    )
