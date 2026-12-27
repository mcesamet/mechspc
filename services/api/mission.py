"""Deterministic first-order mission comparisons in explicit engineering units."""

from math import acos, cos, log, log1p, log10, pi, radians, sqrt
from typing import Annotated

from pydantic import Field, model_validator

from evidence import digest
from materials import Label, Percent, Positive, Record
from science import Design, compare


class Radio(Record):
    frequency_mhz: float = Field(ge=1, le=100000)
    range_km: float = Field(ge=0.001, le=1e9)
    radial_kms: float = Field(ge=-100, le=100, description="Positive for recession")
    phase_index: float = Field(default=1, ge=1, le=100)
    aperture_m: float = Field(default=1, ge=0.001, le=1000)
    rolloff: float = Field(default=0, ge=0, le=1)
    tx_w: float = Field(ge=1e-6, le=1e5)
    tx_dbi: float = Field(ge=-50, le=100)
    rx_dbi: float = Field(ge=-50, le=100)
    losses_db: float = Field(ge=0, le=300)
    channel_khz: float | None = Field(default=None, ge=0.001, le=1e7)
    bandwidth_khz: float = Field(ge=0.001, le=1e7)
    bitrate_kbps: float = Field(ge=0.001, le=1e7)
    noise_k: float = Field(ge=0.1, le=1e6)
    required_db: float = Field(ge=-10, le=100)
    voltage_v: float = Field(ge=0.01, le=1000)
    efficiency_pct: float = Field(ge=0.01, le=100)
    overhead_w: float = Field(ge=0, le=1e5)
    duration_min: float = Field(ge=0, le=1440)
    load_ohm: float = Field(ge=0.01, le=1e6)
    line_ohm: float = Field(ge=0.01, le=1e6)


Minutes = Annotated[float, Field(ge=0, le=1440)]
Nonnegative = Annotated[float, Field(ge=0, le=1e9)]


class Slot(Record):
    minutes: float = Field(gt=0, le=1440)
    solar_pct: Percent
    load_w: Nonnegative
    transmit_min: Minutes

    @model_validator(mode="after")
    def within_slot(self):
        if self.transmit_min > self.minutes:
            raise ValueError("Transmission must fit inside its time slot")
        return self


class Exposure(Record):
    source: Label
    tml_pct: Percent
    cvcm_pct: Percent
    dose_krad: Nonnegative
    rating_krad: Positive
    oxygen_atoms_cm2: float = Field(ge=0, le=1e27)
    yield_cm3_atom: float = Field(ge=0, le=1e-15)
    uv_hours: Nonnegative
    uv_limit_hours: Positive


class Lens(Record):
    focal_mm: float = Field(ge=-1e6, le=1e6)
    gap_before_mm: Nonnegative

    @model_validator(mode="after")
    def power(self):
        if abs(self.focal_mm) < 0.01:
            raise ValueError("Absolute focal length must be at least 0.01 mm")
        return self


class Mission(Record):
    name: Label
    design: Design
    radio: Radio
    station: Label
    altitude_km: float = Field(ge=100, le=100000)
    elevation_deg: float = Field(ge=0, le=90)
    atmosphere_db: float = Field(ge=0, le=300)
    polarization_deg: float = Field(ge=0, le=89.99)
    fade_db: float = Field(ge=0, le=300)
    field_limit_v_m: Positive
    panel_w: Nonnegative
    capacity_wh: Positive
    initial_pct: Percent
    reserve_pct: Percent
    efficiency_pct: float = Field(gt=0, le=100)
    schedule: list[Slot] = Field(min_length=1, max_length=96)
    force_n: Nonnegative
    modulus_gpa: Positive
    yield_mpa: Positive
    exposure: Exposure | None = None
    lenses: list[Lens] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def schedule_matches(self):
        if sum(s.minutes for s in self.schedule) > 1440:
            raise ValueError("Schedule exceeds one day")
        if (
            abs(sum(s.transmit_min for s in self.schedule) - self.radio.duration_min)
            > 1e-8
        ):
            raise ValueError("Scheduled transmission time must equal radio duration")
        return self


def link_budget(r):
    # Independent power-ratio calculation for comparison with the Rust telemetry result.
    match = 4 * r.load_ohm * r.line_ohm / (r.load_ohm + r.line_ohm) ** 2
    eirp = r.tx_w * match * 10 ** (r.tx_dbi / 10)
    wavelength = 299792458 / (r.frequency_mhz * 1e6)
    gain = (wavelength / (4 * pi * r.range_km * 1000)) ** 2
    power = eirp * gain * 10 ** ((r.rx_dbi - r.losses_db) / 10)
    margin = (
        10 * log10(power / (1.380649e-23 * r.noise_k * r.bitrate_kbps * 1000))
        - r.required_db
    )
    return dict(
        margin_db=margin,
        bus_w=r.tx_w * 100 / r.efficiency_pct + r.overhead_w,
        field_v_m=sqrt(376.730313668 * eirp / (4 * pi)) / (1000 * r.range_km),
        screen_m=max(
            2 * r.aperture_m**2 / wavelength, 10 * wavelength, 10 * r.aperture_m
        ),
    )


def pass_limits(m, link):
    r = m.radio
    radius = 6371 + m.altitude_km
    elevation = radians(m.elevation_deg)
    angle = acos(6371 * cos(elevation) / radius) - elevation
    rate = sqrt(398600.4418 / radius**3)
    visible = 2 * max(0, angle) / rate / 60
    loss = m.atmosphere_db - 20 * log10(cos(radians(m.polarization_deg)))
    margin = link["margin_db"] - loss - m.fade_db
    channel = r.channel_khz or r.bandwidth_khz
    snr = 10 ** ((margin + r.required_db) / 10) * r.bitrate_kbps / channel
    capacity = channel * log1p(snr) / log(2)
    rate_limit = min(
        capacity, channel / (1 + r.rolloff), r.bitrate_kbps * 10 ** (margin / 10)
    )
    issues = []
    if r.bitrate_kbps > capacity:
        issues.append("Rate exceeds adjusted capacity")
    if margin < 0:
        issues.append("Insufficient link margin")
    if r.bitrate_kbps * (1 + r.rolloff) > (r.channel_khz or r.bandwidth_khz):
        issues.append("Occupied bandwidth exceeds channel")
    if r.range_km * 1000 < link["screen_m"]:
        issues.append("Inside far-field boundary")
    if link["field_v_m"] > m.field_limit_v_m:
        issues.append("Field limit exceeded")
    elapsed = span = 0.0
    first = None
    for slot in m.schedule:
        if slot.transmit_min:
            if first is None:
                first = elapsed
            span = elapsed + slot.transmit_min - first
        elapsed += slot.minutes
    if span > visible:
        issues.append("Transmission exceeds ideal overhead pass")
    edge = sqrt(m.altitude_km**2 + 4 * 6371 * radius * ((1 - cos(angle)) / 2))
    if not m.altitude_km <= r.range_km <= edge + 1e-8:
        issues.append("Range outside station visibility")
    return dict(
        visibility_min=visible,
        span_min=span,
        edge_km=edge,
        additional_loss_db=loss,
        adjusted_margin_db=margin,
        issues=issues,
        capacity_kbps=capacity,
        rate_limit_kbps=rate_limit,
        requested_mb=r.bitrate_kbps * r.duration_min * 60 / 8000,
    )


def battery(m, bus):
    energy = minimum = m.capacity_wh * m.initial_pct / 100
    eta = m.efficiency_pct / 100
    history = []
    for slot in m.schedule:
        # Transmit at the start so later charging cannot hide an early reserve violation.
        base = m.panel_w * slot.solar_pct / 100 - slot.load_w
        for minutes, watts in (
            (slot.transmit_min, base - bus),
            (slot.minutes - slot.transmit_min, base),
        ):
            delta = minutes / 60 * watts
            energy = min(
                m.capacity_wh, energy + (delta * eta if delta >= 0 else delta / eta)
            )
            minimum = min(energy, minimum)
        history.append(energy)
    return dict(
        end_wh=energy,
        minimum_wh=minimum,
        slot_end_wh=history,
        reserve_margin_wh=minimum - m.capacity_wh * m.reserve_pct / 100,
    )


def environment(e):
    if e is None:
        return None
    return dict(
        tml_margin_pct=1 - e.tml_pct,
        cvcm_margin_pct=0.1 - e.cvcm_pct,
        radiation_margin_krad=e.rating_krad - e.dose_krad,
        uv_margin_hours=e.uv_limit_hours - e.uv_hours,
        erosion_um=e.oxygen_atoms_cm2 * e.yield_cm3_atom * 1e4,
    )


def optical_train(lenses):
    # Ray transfer matrix in air, first translate then refract at each thin lens.
    a, b, c, d = 1.0, 0.0, 0.0, 1.0
    for lens in lenses:
        a, b = a + lens.gap_before_mm * c, b + lens.gap_before_mm * d
        c, d = c - a / lens.focal_mm, d - b / lens.focal_mm
    return dict(
        matrix=[a, b, c, d],
        effective_focal_mm=-1 / c if abs(c) > 1e-12 else None,
        back_focus_mm=-a / c if abs(c) > 1e-12 else None,
    )


def evaluate_mission(m: Mission):
    design = m.design
    result = compare(design)
    row = result["rows"][design.selected]
    stock = design.stocks[design.selected]
    area = (
        pi
        / 4
        * (design.outer_mm - design.inner_mm)
        * (design.outer_mm + design.inner_mm)
    )
    stress = m.force_n / area
    mechanical = dict(
        stress_mpa=stress,
        yield_margin_mpa=m.yield_mpa - stress,
        extension_um=stress * design.length_mm / m.modulus_gpa,
        axial_mode_hz=sqrt(m.modulus_gpa * 1e9 / (1000 * stock.density_g_cm3))
        / (4 * design.length_mm * 0.001),
    )
    link = link_budget(m.radio)
    contact = pass_limits(m, link)
    energy = battery(m, link["bus_w"])
    env = environment(m.exposure)
    issues = contact.pop("issues") + row["missing"] + row["exceeded"]
    if mechanical["yield_margin_mpa"] < 0:
        issues.append("Axial yield exceeded")
    if energy["reserve_margin_wh"] < 0:
        issues.append("Battery reserve violated")
    if env is None:
        issues.append("Exposure evidence missing")
    elif any(v < 0 for v in env.values()):
        issues.append("Exposure limit exceeded")
    if row["bench"] and row["bench"]["status"] != "compared":
        issues.append("Bench comparison unavailable")
    candidates = [
        dict(
            stock=s.name,
            mass_g=v["mass_g"],
            cost_usd=v["cost_usd"],
            movement_um=v["movement_um"],
            uncertainty_um=v["movement_u_um"],
        )
        for s, v in zip(design.stocks, result["rows"])
        if not v["missing"] and not v["exceeded"]
    ]
    return dict(
        solver="mission-1",
        input_digest=digest(m.model_dump()),
        equation_revision=result["equation_register"]["revision"],
        link=link,
        contact=contact,
        battery=energy,
        structure=mechanical,
        environment=env,
        optics=optical_train(m.lenses),
        payload=row,
        lightest_first=sorted(candidates, key=lambda v: v["mass_g"]),
        issues=issues,
    )


class MissionKey(Record):
    identifier: str = Field(pattern=r"^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$")


class MissionSummary(MissionKey):
    """Numeric disclosure boundary. Omit names, original data and free text."""

    adjusted_margin_db: float
    reserve_margin_wh: float
    visibility_min: float
    issue_count: int = Field(ge=0)
