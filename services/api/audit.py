"""Check selected results with the compiled Lean rational functions."""

from fractions import Fraction
from functools import lru_cache
from hashlib import file_digest
from math import isclose
from pathlib import Path
from shutil import which
import subprocess
from fastapi import HTTPException

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from equations import REGISTER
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
    return check_values(inputs, actual, result["solver"], result["engine"], stock.name)


class NumericFields(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class RadioInputs(NumericFields):
    frequency_mhz: float = Field(ge=1, le=100000)
    range_km: float = Field(ge=.001, le=1e9)
    radial_kms: float = Field(ge=-100, le=100)
    phase_index: float = Field(ge=1, le=100)
    aperture_m: float = Field(ge=.001, le=1000)
    bitrate_kbps: float = Field(ge=.001, le=1e7)
    rolloff: float = Field(ge=0, le=1)
    noise_k: float = Field(ge=.1, le=1e6)
    bandwidth_khz: float = Field(ge=.001, le=1e7)
    tx_w: float = Field(ge=1e-6, le=1e5)
    efficiency_pct: float = Field(ge=.01, le=100)
    overhead_w: float = Field(ge=0, le=1e5)
    duration_min: float = Field(ge=0, le=1440)
    voltage_v: float = Field(ge=.01, le=1000)
    load_ohm: float = Field(ge=.01, le=1e6)
    line_ohm: float = Field(ge=.01, le=1e6)


class RadioBudget(NumericFields):
    wavelength_m: float
    medium_wavelength_m: float
    period_s: float
    photon_j: float
    delay_ms: float
    doppler_hz: float
    far_field_m: float
    occupied_khz: float
    noise_dbm: float = Field(ge=-500, le=500)
    bus_w: float
    energy_wh: float
    tx_heat_w: float
    current_a: float
    data_mb: float
    vswr: float


class Revision(BaseModel):
    revision: str


class RadioReport(BaseModel):
    solver: Literal["free-space-3"]
    equation_register: Revision
    scenario: RadioInputs
    budget: RadioBudget


def verify_radio(report: RadioReport):
    if report.equation_register.revision != REGISTER["revision"]:
        raise HTTPException(409, "Radio and checker equation revisions differ")
    # Model order is the fixed protocol in Audit.lean. Preserve binary64 values,
    # especially efficiency immediately below 100 percent.
    inputs = list(map(Fraction, report.scenario.model_dump().values()))
    actual = report.budget.model_dump()
    actual = {
        ("noise_w" if k == "noise_dbm" else k):
        (10 ** ((v - 30) / 10) if k == "noise_dbm" else v)
        for k, v in actual.items()
    }
    return check_values(inputs, actual, report.solver, "submitted radio budget", None, ("radio",))


def check_values(inputs, actual, solver, engine, stock, prefix=()):
    fractions = list(prefix) + [f"{x.numerator}/{x.denominator}" for x in inputs]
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
        register_revision=REGISTER["revision"],
        checker_arguments=fractions,
        solver=solver,
        engine=engine,
        stock=stock,
        status="mismatch"
        if any(not c["agrees"] for c in checks)
        else "partial"
        if len(checks) < len(actual)
        else "agree",
        checks=checks,
        skipped=[key for key, value in actual.items() if value is None],
    )
