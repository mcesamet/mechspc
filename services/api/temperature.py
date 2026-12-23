"""Piecewise-linear, single-phase measurements for a free uniform part."""

from math import fsum, hypot
from typing import Literal

from pydantic import Field, model_validator

from materials import Positive, Record


class Sample(Record):
    temperature_c: float = Field(ge=-273.15, le=10000)
    cte_um_mk: float = Field(ge=-10000, le=10000)
    cte_u: float | None = Field(default=None, ge=0, le=10000)
    conductivity_w_mk: Positive | None = None
    heat_capacity_j_kgk: Positive | None = None
    conductivity_u: float | None = Field(default=None, ge=0, le=1e6)
    heat_capacity_u: float | None = Field(default=None, ge=0, le=1e6)


class TemperatureCurve(Record):
    reference: str = Field(min_length=1, max_length=300)
    correlation: Literal["independent", "shared"]
    points: list[Sample] = Field(min_length=2, max_length=100)

    @model_validator(mode="after")
    def validate_points(self):
        thermal = self.points[0].conductivity_w_mk is not None
        previous = None
        for point in self.points:
            if previous is not None and point.temperature_c <= previous:
                raise ValueError("Temperatures must be strictly increasing")
            previous = point.temperature_c
            if (point.conductivity_w_mk is not None) != thermal or (
                point.heat_capacity_j_kgk is not None
            ) != thermal:
                raise ValueError(
                    "Provide conductivity and specific heat at every point or leave both blank"
                )
            if not thermal and (
                point.conductivity_u is not None or point.heat_capacity_u is not None
            ):
                raise ValueError(
                    "Thermal uncertainty needs conductivity and specific heat"
                )
        return self


def evaluate_curve(curve, start, end, length, density, density_u):
    """Return None outside the measured interval. Integrate nodal basis functions once."""
    points = curve.points
    low, high = sorted((start, end))
    if low < points[0].temperature_c or high > points[-1].temperature_c:
        return None
    integral = [0.0] * len(points)
    endpoint = [0.0] * len(points)
    segments = []
    for i, (a, b) in enumerate(zip(points, points[1:])):
        x, y = a.temperature_c, b.temperature_c
        if x <= end <= y:
            endpoint[i], endpoint[i + 1] = (y - end) / (y - x), (end - x) / (y - x)
        left, right = max(low, x), min(high, y)
        if right <= left:
            continue
        w0, w1 = (left - x) / (y - x), (right - x) / (y - x)
        width = right - left
        integral[i] += width * ((1 - w0) + (1 - w1)) / 2
        integral[i + 1] += width * (w0 + w1) / 2
        alpha, beta = a.cte_um_mk, b.cte_um_mk
        segments.append(
            (left, right, (1 - w0) * alpha + w0 * beta, (1 - w1) * alpha + w1 * beta)
        )

    def value(weights, field):
        return fsum(w * getattr(p, field) for p, w in zip(points, weights) if w)

    def uncertainty(weights, field):
        # A shared knot is one measurement, even when two intervals touch it.
        terms = []
        for p, w in zip(points, weights):
            if w:
                u = getattr(p, field)
                if u is None:
                    return None
                terms.append(w * u)
        return fsum(terms) if curve.correlation == "shared" else hypot(*terms)

    # Signed integral from the actual starting point. Check stationary points
    # where the local coefficient changes sign, as well as segment boundaries.
    peak, peak_c, accumulated = 0.0, start, 0.0
    if end < start:
        segments = [(b, a, v, u) for a, b, u, v in reversed(segments)]
    for a, b, u, v in segments:
        if u * v < 0:
            offset = (b - a) * u / (u - v)
            candidate = abs(accumulated + offset * u / 2)
            if candidate > peak:
                peak, peak_c = candidate, a + offset
        accumulated += (b - a) * (u + v) / 2
        if abs(accumulated) > peak:
            peak, peak_c = abs(accumulated), b
    span = high - low
    end_cte = value(endpoint, "cte_um_mk")
    u = uncertainty(integral, "cte_u")
    result = dict(
        end_c=end,
        end_cte=end_cte,
        mean_cte=value(integral, "cte_um_mk") / span if span else end_cte,
        movement_u_um=None if u is None else u * length / 1000,
        peak_um=peak * length / 1000,
        peak_c=peak_c,
    )
    if points[0].conductivity_w_mk is not None:
        k = value(endpoint, "conductivity_w_mk")
        cp = value(endpoint, "heat_capacity_j_kgk")
        ku = uncertainty(endpoint, "conductivity_u")
        cpu = uncertainty(endpoint, "heat_capacity_u")
        diffusivity = k / (1000 * density * cp)
        du = (
            None
            if None in (ku, cpu, density_u)
            else diffusivity * hypot(ku / k, cpu / cp, density_u / density)
        )
        result.update(
            conductivity_w_mk=k,
            heat_capacity_j_kgk=cp,
            conductivity_u=ku,
            heat_capacity_u=cpu,
            diffusivity_m2_s=diffusivity,
            diffusivity_u=du,
            sensible_j_kg=value(integral, "heat_capacity_j_kgk")
            * (1 if end >= start else -1),
        )
    return result
