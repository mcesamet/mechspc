"""Check selected results with the compiled Lean rational functions."""

from fractions import Fraction
from math import isclose
from pathlib import Path
from shutil import which
import subprocess
from fastapi import HTTPException

from science import Design, compare

BINARY = Path(
    which("mechspc-audit")
    or Path(__file__).resolve().parent / "../../.lake/build/bin/audit"
)


def verify(design: Design):
    result = compare(design)
    stock = design.stocks[design.selected]
    row = result["rows"][design.selected]
    thermal = row["curve_result"] or {}
    k = thermal.get("conductivity_w_mk")
    cp = thermal.get("heat_capacity_j_kgk")
    if stock.thermal:
        k, cp = stock.thermal.conductivity_w_mk, stock.thermal.heat_capacity_j_kgk
    # Placeholders are never reported as evidence for absent properties.
    args = [
        design.outer_mm,
        design.inner_mm,
        design.length_mm,
        stock.density_g_cm3,
        design.delta_k,
        row["mean_cte"] or 0,
        k or 1,
        cp or 1,
    ]
    inputs = [Fraction(str(x)) for x in args]
    try:
        process = subprocess.run(
            [str(BINARY), *[f"{x.numerator}/{x.denominator}" for x in inputs]],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
        values = process.stdout.splitlines()
        if len(values) != 4:
            raise ValueError
        references = [float(Fraction(x)) for x in values]
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        ZeroDivisionError,
        OverflowError,
    ) as exc:
        raise HTTPException(
            503, "Lean checker unavailable or returned invalid output"
        ) from exc
    actual = dict(
        volume_mm3=result["volume_mm3"],
        mass_g=row["mass_g"],
        movement_um=row["movement_um"],
        diffusivity_m2_s=row["diffusivity_m2_s"],
    )
    checks = [
        dict(
            quantity=key,
            actual=value,
            reference=ref,
            exact=exact,
            agrees=isclose(value, ref, rel_tol=2e-12, abs_tol=0),
        )
        for (key, value), ref, exact in zip(actual.items(), references, values)
        if value is not None
    ]
    return dict(
        solver=result["solver"],
        engine=result["engine"],
        stock=stock.name,
        status="mismatch"
        if any(not c["agrees"] for c in checks)
        else "partial"
        if len(checks) < 4
        else "agree",
        checks=checks,
        skipped=[key for key, value in actual.items() if value is None],
    )
