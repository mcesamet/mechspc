"""Check selected results with the compiled Lean rational functions."""

from fractions import Fraction
from functools import lru_cache
from hashlib import file_digest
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


RELATIVE = 2e-12


@lru_cache(maxsize=1)
def checker_digest(path, inode, mtime_ns, size):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify(design: Design):
    return check_result(design, compare(design))


def check_result(design, result):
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
    # Preserve the binary diameter difference even for adjacent floats.
    inputs = [Fraction(x) for x in args[:2]] + [Fraction(str(x)) for x in args[2:]]
    actual = dict(
        volume_mm3=result["volume_mm3"],
        mass_g=row["mass_g"],
        movement_um=row["movement_um"],
        diffusivity_m2_s=row["diffusivity_m2_s"],
    )
    if row["optical"]:
        optics = stock.optics
        inputs.extend(map(Fraction, (optics.n_f, optics.n_d, optics.n_c)))
        for line, shift in zip("FdC", row["optical"]["shifts_um"], strict=True):
            actual[f"focus_{line}_um"] = shift
        actual["spread_um"] = row["optical"]["spread_um"]
    fractions = [f"{x.numerator}/{x.denominator}" for x in inputs]
    try:
        binary = Path(BINARY)
        stat = binary.stat()
        digest = checker_digest(binary, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        process = subprocess.run(
            [str(binary), *fractions],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
        values = process.stdout.splitlines()
        if len(values) != len(actual):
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
    checks = [
        dict(
            quantity=key,
            actual=value,
            reference=ref,
            exact=exact,
            agrees=isclose(value, ref, rel_tol=RELATIVE, abs_tol=0),
        )
        for (key, value), ref, exact in zip(actual.items(), references, values)
        if value is not None
    ]
    return dict(
        checker_sha256=digest,
        relative_tolerance=RELATIVE,
        absolute_tolerance=0,
        register_revision=result["equation_register"]["revision"],
        checker_arguments=fractions,
        solver=result["solver"],
        engine=result["engine"],
        stock=stock.name,
        status="mismatch"
        if any(not c["agrees"] for c in checks)
        else "partial"
        if len(checks) < len(actual)
        else "agree",
        checks=checks,
        skipped=[key for key, value in actual.items() if value is None],
    )
