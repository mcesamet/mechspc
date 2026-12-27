"""Air-spaced plane plates and a calibrated repeatability check."""
from math import hypot, sqrt
from statistics import mean, stdev
from typing import Annotated, Literal

from pydantic import Field, model_validator

from evidence import Digest, digest
from materials import Label, Positive, Record

Tolerance = Annotated[float, Field(ge=0, le=1e6)]
Distance = Annotated[float, Field(ge=-1e8, le=1e8)]


class Plate(Record):
    glass: Label
    thickness_mm: Positive
    tolerance_mm: Tolerance

    @model_validator(mode="after")
    def thickness(self):
        if self.tolerance_mm >= self.thickness_mm:
            raise ValueError("Thickness tolerance must leave positive glass")
        return self


class Camera(Record):
    f_number: float = Field(ge=.5, le=256)
    tolerance_mm: Tolerance
    additional: list[Plate] = Field(max_length=7)


class Bench(Record):
    stock: Label
    target: Literal["movement_um", "focus_d_um"]
    instrument: Label
    calibration: Label
    zero_um: Distance
    scale: float = Field(gt=0, le=1000)
    calibration_u_um: Tolerance
    readings_um: list[Distance] = Field(min_length=2, max_length=100)
    binding: Digest


def validate_camera(design, catalog):
    if design.camera:
        if design.shape != "window" or design.camera.tolerance_mm >= design.length_mm:
            raise ValueError("A plate stack requires a window with positive minimum thickness")
        if any(p.glass not in catalog for p in design.camera.additional):
            raise ValueError("Select additional glass from the optical catalog")


def stack(design, stock, catalog):
    setup = design.camera
    if not setup or not stock.optics:
        return None
    layers = [(stock.optics.model_dump(), design.length_mm, setup.tolerance_mm)]
    layers.extend((catalog[p.glass]["optics"], p.thickness_mm, p.tolerance_mm)
                  for p in setup.additional)
    # tan(theta) = 1/(2N). Snell's law gives tan(theta')/tan(theta)
    # = 1/sqrt(n^2 + (n^2 - 1) tan^2(theta)) for an air-to-glass surface.
    lines = []
    for key, wavelength in (("n_f", 486.13), ("n_d", 587.56), ("n_c", 656.27)):
        paraxial = edge = bound = 0.
        for optics, t, u in layers:
            n = optics[key]
            coefficient = 1000 * (1 - 1/n)
            paraxial += t * coefficient
            bound += u * coefficient
            edge += 1000 * t * (1 - 1/sqrt(n*n + (n*n-1)/(4*setup.f_number**2)))
        lines.append(dict(wavelength_nm=wavelength, paraxial_um=paraxial, marginal_um=edge,
                          tolerance_um=bound, airy_diameter_um=2.44*wavelength*setup.f_number/1000))
    return dict(lines=lines, spread_um=lines[0]["paraxial_um"] - lines[2]["paraxial_um"])


def binding(design, stock):
    return digest(dict(stock=stock.model_dump(exclude={"review","library_origin"}),
                       design=design.model_dump(exclude={"stocks","selected","bench","last_lab_import"})))


def bench_result(design, stock, movement, stack_result):
    run = design.bench
    if not run or run.stock != stock.name:
        return None
    if binding(design, stock) != run.binding:
        return {"status":"stale"}
    predicted = movement if run.target == "movement_um" else (
        stack_result["lines"][1]["paraxial_um"] if stack_result else None)
    if predicted is None:
        return {"status":"prediction unavailable"}
    values = [(v-run.zero_um)*run.scale for v in run.readings_um]
    observed = mean(values)
    repeat = stdev(values)/sqrt(len(values))
    combined = hypot(repeat, run.calibration_u_um)
    return dict(status="compared", target=run.target, observed_um=observed,
                predicted_um=predicted, residual_um=observed-predicted,
                repeatability_u_um=repeat, instrument_u_um=combined)
