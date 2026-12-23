"""Offline scientific checks. Run with a workbench export or the reference spacer."""

import argparse
import json
import math
import os
from pathlib import Path
from importlib.metadata import version

os.environ.update(
    PYBAMM_DISABLE_TELEMETRY="true",
    OPENMDAO_REPORTS="0",
    MPLBACKEND="Agg",
    OMP_NUM_THREADS="1",
)
import numpy as np


def check(design):
    records = {}

    def record(package, metric, value, reference, rtol=1e-6):
        value = float(value)
        if not math.isclose(value, reference, rel_tol=rtol, abs_tol=1e-10):
            raise ArithmeticError(f"{package}: {value} != {reference}")
        records[package] = dict(
            version=version(package),
            metric=metric,
            value=value,
            reference=float(reference),
        )

    from pint import UnitRegistry

    u = UnitRegistry()
    outer, inner, length = (
        float(design[x]) for x in ["outer_mm", "inner_mm", "length_mm"]
    )
    if not (0 <= inner < outer <= 1e6 and 0 < length <= 1e6):
        raise ValueError("Invalid part dimensions")
    stock = design["stocks"][design["selected"]]
    rho = float(stock["density_g_cm3"])
    volume = math.pi * (outer - inner) * (outer + inner) * length / 4
    mass = volume * rho / 1000
    record(
        "Pint",
        "Part mass (g)",
        (volume * u.mm**3 * rho * u.g / u.cm**3).to("g").magnitude,
        mass,
    )

    from uncertainties import ufloat

    record(
        "uncertainties",
        "Mass σ for 0.01 mm axial σ (g)",
        (mass * ufloat(length, 0.01) / length).std_dev,
        mass * 0.01 / length,
    )

    import openmdao.api as om

    model = om.Problem(reports=False)
    model.model.add_subsystem("part", om.ExecComp("mass = area * depth * density"))
    model.setup()
    model.set_val("part.area", volume / length)
    model.set_val("part.depth", length)
    model.set_val("part.density", rho / 1000)
    model.run_model()
    record("openmdao", "Part mass (g)", model.get_val("part.mass").item(), mass)

    import gmsh

    gmsh.initialize([])
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("part")
        cad = gmsh.model.occ
        body = cad.addCylinder(0, 0, 0, 0, 0, length, outer / 2)
        if inner:
            bore = cad.addCylinder(0, 0, 0, 0, 0, length, inner / 2)
            shapes, _ = cad.cut([(3, body)], [(3, bore)])
            body = shapes[0][1]
        cad.synchronize()
        record("gmsh", "CAD volume (mm³)", cad.getMass(3, body), volume)
    finally:
        gmsh.finalize()

    import pyvista as pv

    def cylinder(d):
        if not d:
            return 0
        return pv.Cylinder(radius=d / 2, height=length, resolution=256).volume

    record(
        "pyvista",
        "Faceted volume (mm³)",
        cylinder(outer) - cylinder(inner),
        volume,
        0.001,
    )

    from poppy.misc import airy_1d

    # Use the opening for a spacer, otherwise the full disk diameter.
    aperture = (inner or outer) / 1000
    zero = 1.219669891 * 550e-9 / aperture * 180 / math.pi * 3600
    r, intensity = airy_1d(aperture, 550e-9, 151, zero / 100)
    record(
        "poppy",
        "Ideal clear aperture first minimum (arcsec)",
        r[np.argmin(intensity)],
        zero,
    )
    from rayoptics.raytr.raytrace import bend

    n = (stock.get("optics") or {}).get("n_d", 1.5)
    out = bend(np.array([0.5, 0, math.sqrt(0.75)]), np.array([0, 0, 1]), 1.0, n)
    record("rayoptics", "sin refracted angle at 30 degrees", out[0], 0.5 / n)

    from SALib.sample import sobol
    from SALib.analyze import sobol as analyze

    problem = dict(num_vars=2, names=["a", "b"], bounds=[[0, 1], [0, 1]])
    samples = sobol.sample(problem, 1024, seed=12)
    indices = analyze.analyze(problem, samples[:, 0] + 2 * samples[:, 1], seed=12)
    record(
        "SALib", "Additive example second Sobol index S1", indices["S1"][1], 0.8, 0.01
    )

    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting

    front = NonDominatedSorting().do(
        np.array([[1, 2], [2, 1], [3, 3]]), only_non_dominated_front=True
    )
    record("pymoo", "Trade-off reference frontier size", len(front), 2)

    from skfem import Basis, MeshLine, ElementLineP1, asm
    from skfem.models.poisson import laplace

    basis = Basis(MeshLine(np.linspace(0, 1, 9)), ElementLineP1())
    k = asm(laplace, basis).toarray()
    record(
        "scikit-fem",
        "Unit bar end displacement",
        np.linalg.solve(k[1:, 1:], np.eye(8)[-1])[-1],
        1.0,
    )

    from sgp4.api import Satrec

    sat = Satrec.twoline2rv(
        "1 00005U 58002B   00179.78495062  .00000023  00000-0  28098-4 0  4753",
        "2 00005  34.2682 348.7242 1859667 331.7664  19.3264 10.82419157413667",
    )
    err, position, _ = sat.sgp4(sat.jdsatepoch, sat.jdsatepochF)
    if err:
        raise ValueError(err)
    record("sgp4", "Vallado 00005 epoch TEME x (km)", position[0], 7022.465293)
    from astropy.constants import c
    import astropy.units as au

    record(
        "astropy",
        "One-way light time at 1000 km (ms)",
        (1000 * au.km / c).to_value(au.ms),
        3.335640952,
    )

    import pybamm

    model = pybamm.BaseModel()
    charge = pybamm.Variable("Charge [Ah]")
    model.rhs = {charge: pybamm.Scalar(-1 / 3600)}
    model.initial_conditions = {charge: pybamm.Scalar(2)}
    model.variables = {"Charge [Ah]": charge}
    solution = pybamm.Simulation(model, solver=pybamm.IDAKLUSolver()).solve([0, 1800])
    record(
        "pybamm",
        "2 Ah ideal cell after 30 min at 1 A (Ah)",
        solution["Charge [Ah]"].entries[-1],
        1.5,
    )

    import cantera as ct

    gas = ct.Solution("air.yaml")
    gas.TP = 300, ct.one_atm
    record("cantera", "Standard air at 300 K (kg/m³)", gas.density, 1.177, 0.005)

    from pycalphad import Database, calculate

    db = Database("""ELEMENT AL FCC_A1 26.98 0 0 !
ELEMENT CU FCC_A1 63.55 0 0 !
TYPE_DEFINITION % SEQ * !
PHASE MIX % 1 1 !
CONSTITUENT MIX :AL,CU: !
PARAMETER G(MIX,AL;0) 298.15 0; 6000 N !
PARAMETER G(MIX,CU;0) 298.15 0; 6000 N !
""")
    result = calculate(
        db, ["AL", "CU"], "MIX", T=500, P=101325, points=np.array([[0.5, 0.5]])
    )
    record(
        "pycalphad",
        "Ideal equimolar mixing ΔG at 500 K (J/mol)",
        result.GM.values.item(),
        -8.3145 * 500 * math.log(2),
        0.0001,
    )
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("export", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    design = dict(
        outer_mm=30,
        inner_mm=24,
        length_mm=20,
        selected=0,
        stocks=[dict(density_g_cm3=2.7)],
    )
    payload = {}
    if args.export:
        payload = json.loads(args.export.read_text())
        design = payload.get("design", payload)
    if "scenario" in payload:
        from rf_check import radio_checks

        checks = radio_checks(payload)
    else:
        checks = check(design)
    args.out.write_text(json.dumps(checks, indent=2, allow_nan=False) + "\n")
    print(f"{len(checks.get('checks', checks))} checks passed")
