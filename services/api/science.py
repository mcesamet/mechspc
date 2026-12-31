"""Uniform free expansion for an annulus or plane-parallel window. All units are explicit."""

from decimal import Decimal
from equations import trace
from camera import Bench, Camera, validate_camera, stack, bench_result
from evidence import Reading, Selection, assess, check_sources
from polymers import Humidity, MaterialIdentity, PolymerEvidence, check_link, screen
from procurement import Pack, order
from math import isclose, pi
from pydantic import AfterValidator, Field, model_validator
from typing import Annotated, Literal
from temperature import TemperatureCurve, evaluate_curve
from materials import (
    Label,
    Positive,
    Record,
    Review,
    Specification,
    Thermal,
    review_status,
)
import json
from datetime import date
from pathlib import Path

try:
    import mechspc_native as native
except ModuleNotFoundError as exc:
    if exc.name != "mechspc_native":
        raise
    native = None


class Component(Record):
    name: Label
    mass_pct: float = Field(ge=0, le=100)
    molar_g_mol: Positive


class Optics(Record):
    vendor: Label
    n_f: float = Field(gt=1, le=3)
    n_d: float = Field(gt=1, le=3)
    n_c: float = Field(gt=1, le=3)


class Measurement(Record):
    """Evidence for a specific value, in the same units as its stock field."""

    citation: Label
    method: Label
    conditions: Label
    license: Label
    direction: Label | None = None
    standard_uncertainty: float | None = Field(default=None, ge=0, le=1e6)


def calendar_date(value: str):
    date.fromisoformat(value)
    return value


CalendarDate = Annotated[
    str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(calendar_date)
]


class ProcessStep(Record):
    performed: CalendarDate
    operation: Label
    facility: Label
    record: Label
    temperature_c: float | None = Field(default=None, ge=-273.15, le=10000)
    duration_min: float | None = Field(default=None, gt=0, le=1e8)

    @model_validator(mode="after")
    def thermal_pair(self):
        if (self.temperature_c is None) != (self.duration_min is None):
            raise ValueError("Provide both treatment temperature and duration")
        return self


class Certificate(Record):
    number: Label
    issuer: Label
    issued: CalendarDate
    lot: Label
    property: Literal["identity", "density", "expansion", "thermal", "optics", "composition"]
    reference: str = Field(min_length=1, max_length=300)
    sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")


class Provenance(Record):
    """Identity and citation supplied by the builder for one stock revision."""

    processes: list[ProcessStep] = Field(default_factory=list, max_length=32,
                                         exclude_if=lambda value: not value)
    certificates: list[Certificate] = Field(default_factory=list, max_length=32,
                                             exclude_if=lambda value: not value)
    density: Measurement | None = None
    expansion: Measurement | None = None
    grade: Label
    condition: Label
    reference: Label
    supplier: Label | None = None
    lot: Label | None = None
    quote_date: CalendarDate | None = None
    # Preserve the canonical representation used by existing approvals and snapshots.
    quote_valid_until: CalendarDate | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def check_supplier(self):
        if (self.processes or self.certificates) and not self.lot:
            raise ValueError("Manufacturing and certificate records require a supplier lot")
        if any(a.performed > b.performed for a, b in zip(self.processes, self.processes[1:])):
            raise ValueError("List manufacturing steps in chronological order")
        if any(c.lot != self.lot for c in self.certificates):
            raise ValueError("Certificate lot must match the stock lot")
        if len({(c.issuer.casefold(), c.number.casefold(), c.property)
                for c in self.certificates}) != len(self.certificates):
            raise ValueError("Duplicate certificate for the same property")
        if self.quote_valid_until and (
            not self.quote_date or self.quote_valid_until < self.quote_date
        ):
            raise ValueError("Enter a quote date on or before the expiry date")
        if (self.lot or self.quote_date) and not self.supplier:
            raise ValueError("Provide a supplier for a lot or quote")
        return self


class LibraryOrigin(Record):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    version: int = Field(ge=1)


class GlassThermal(Thermal):
    """A separately cited input for one glass grade, outside its catalog record."""

    glass: Label
    basis: Literal["datasheet", "measurement", "simulation", "model", "design", "example"]


class Stock(Record):
    readings: list[Reading] = Field(default_factory=list, max_length=32, exclude_if=lambda v: not v)
    selections: list[Selection] = Field(default_factory=list, max_length=2, exclude_if=lambda v: not v)
    identity: MaterialIdentity | None = Field(default=None, exclude_if=lambda v: v is None)
    polymer: PolymerEvidence | None = Field(default=None, exclude_if=lambda v: v is None)
    pack: Pack | None = Field(default=None, exclude_if=lambda v: v is None)
    curve: TemperatureCurve | None = None
    library_origin: LibraryOrigin | None = None
    specification: Specification | None = None
    thermal: GlassThermal | Thermal | None = None
    review: Review | None = None
    provenance: Provenance | None = None
    min_c: float | None = Field(default=None, ge=-273.15, le=10000)
    max_c: float | None = Field(default=None, ge=-273.15, le=10000)
    end_cte: float | None = Field(default=None, ge=-10000, le=10000)
    optics: Optics | None = None
    name: Label
    density_g_cm3: Positive
    cte_um_mk: float | None = Field(ge=-10000, le=10000)
    price_usd: float | None = Field(ge=0, le=1e7)
    source: str = Field(max_length=300)
    composition: list[Component] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_mixture(self):
        check_sources(self)
        if self.polymer:
            check_link(self.identity, self.polymer, self.provenance)
        if (self.min_c is None) != (self.max_c is None) or (
            self.min_c is not None and self.min_c >= self.max_c
        ):
            raise ValueError(
                "Provide an increasing temperature range with both endpoints"
            )
        if self.end_cte is not None and (self.min_c is None or self.cte_um_mk is None):
            raise ValueError("Linear expansion needs a range and both coefficients")
        if self.curve and any(
            x is not None
            for x in (
                self.cte_um_mk,
                self.min_c,
                self.max_c,
                self.end_cte,
                self.thermal,
                self.optics,
            )
        ):
            raise ValueError(
                "A measured curve replaces scalar CTE, temperature bounds and single-point thermal data"
            )
        if self.provenance:
            evidence = self.provenance.expansion
            if evidence and self.cte_um_mk is None and not self.curve:
                raise ValueError("Expansion evidence needs a CTE value")
            if (
                evidence
                and evidence.standard_uncertainty is not None
                and (self.end_cte is not None or self.curve is not None)
            ):
                raise ValueError("CTE uncertainty requires a constant coefficient")
            if not self.source:
                raise ValueError("Include a source for the material record")
            if self.provenance.quote_date and self.price_usd is None:
                raise ValueError("Include the stock price for a dated quote")
        if self.specification and self.composition:
            raise ValueError("Choose exact composition or an interval specification")
        if self.review and not self.provenance:
            raise ValueError("A review requires traceable stock")
        supplement = isinstance(self.thermal, GlassThermal)
        if supplement and (not self.optics or self.thermal.glass != self.name):
            raise ValueError("Supplemental thermal data must identify the selected catalog glass")
        if self.optics:
            record = self.model_dump(exclude={"price_usd", "library_origin", "curve", "pack"})
            # Compare the immutable catalog facts separately. Ordinary scalar
            # data cannot replace a catalog field or pose as a grade supplement.
            if supplement:
                record["thermal"] = None
            if record != CATALOG.get(self.name):
                raise ValueError("Catalog properties do not match the reference record")
        if self.composition:
            unique(self.composition)
            if not isclose(
                sum(x.mass_pct for x in self.composition), 100, abs_tol=1e-6, rel_tol=0
            ):
                raise ValueError("Mass percentages must add to 100")
        return self


def evidence_profile(stock):
    source = stock.provenance
    result = {}
    for key in ("density", "expansion", "thermal", "optics", "composition"):
        measurement = getattr(source, key, None)
        available = {
            "density": True,
            "expansion": stock.cte_um_mk is not None or stock.curve is not None,
            "thermal": stock.thermal is not None or bool(stock.curve and stock.curve.points[0].conductivity_w_mk is not None),
            "optics": stock.optics is not None,
            "composition": bool(stock.composition or stock.specification),
        }[key]
        certificates = [c.number for c in source.certificates if c.property == key] if source else []
        basis = ("missing" if not available else
                 "measurement with uncertainty" if measurement and measurement.standard_uncertainty is not None else
                 "measurement" if measurement else
                 "certificate referenced" if certificates else
                 "curve reference" if stock.curve and key in ("expansion", "thermal") else
                 "supplemental " + stock.thermal.basis if key == "thermal" and isinstance(stock.thermal, GlassThermal) else
                 "thermal reference" if key == "thermal" else "value only")
        result[key] = dict(
            basis=basis,
            available=available,
            measurement=bool(measurement),
            uncertainty=bool(measurement and measurement.standard_uncertainty is not None),
            certificates=certificates,
        )
    return result


def unique(items):
    if len({x.name.casefold() for x in items}) != len(items):
        raise ValueError("Use distinct names")


CATALOG = {
    r["name"]: {
        **r,
        "end_cte": None,
        "provenance": None,
        "specification": None,
        "thermal": None,
        "review": None,
    }
    for r in json.loads(Path(__file__).with_name("glasses.json").read_text(encoding="utf-8"))
}
for item in CATALOG.values():
    item.pop("price_usd")


class SourceLink(Record):
    application: Label
    document: str = Field(min_length=1, max_length=300)
    revision: Label | None = None
    sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")


class Design(Record):
    camera: Camera | None = Field(default=None, exclude_if=lambda v: v is None)
    bench: Bench | None = Field(default=None, exclude_if=lambda v: v is None)
    humidity_pct: Humidity | None = Field(default=None, exclude_if=lambda v: v is None)
    quantity: int = Field(default=1, ge=1, le=1_000_000, exclude_if=lambda v: v == 1)
    last_lab_import: str | None = Field(default=None, min_length=1, max_length=500, exclude_if=lambda v: v is None)
    source_link: SourceLink | None = Field(default=None, exclude_if=lambda v: v is None)
    purchase_date: CalendarDate | None = None
    require_review: bool = False
    start_c: float = Field(default=20.0, ge=-273.15, le=10000)
    shape: Literal["spacer", "window"] = "spacer"
    name: Label
    outer_mm: Positive
    inner_mm: float = Field(ge=0, le=1e6)
    length_mm: Positive
    delta_k: float = Field(ge=-2000, le=2000)
    mass_limit_g: Positive
    movement_limit_um: Positive
    budget_usd: Positive
    shared_usd: float = Field(ge=0, le=1e7)
    stocks: list[Stock] = Field(min_length=1, max_length=30)
    selected: int = Field(ge=0)

    def end_temperature(self):
        return float(Decimal(str(self.start_c)) + Decimal(str(self.delta_k)))

    @model_validator(mode="after")
    def check(self):
        if self.end_temperature() < -273.15:
            raise ValueError("Final temperature is below absolute zero")
        if self.shape == "window" and self.inner_mm != 0:
            raise ValueError("A solid window requires zero bore")
        if self.shape == "spacer" and self.inner_mm <= 0:
            raise ValueError("A spacer needs a positive bore")
        if self.inner_mm >= self.outer_mm:
            raise ValueError("Inner diameter must be less than outer diameter")
        if self.selected >= len(self.stocks):
            raise ValueError("Select an available material")
        validate_camera(self, CATALOG)
        unique(self.stocks)
        return self


def expansion(stock: Stock, start: float, end: float):
    if stock.min_c is not None and (
        min(start, end) < stock.min_c or max(start, end) > stock.max_c
    ):
        return None, "Outside CTE range"
    if stock.cte_um_mk is None:
        return None, "Missing CTE"
    if stock.end_cte is None:
        return stock.cte_um_mk, None
    # The interval mean of a linear CTE is its value at the midpoint.
    ratio = ((start + end) / 2 - stock.min_c) / (stock.max_c - stock.min_c)
    return stock.cte_um_mk + ratio * (stock.end_cte - stock.cte_um_mk), None


def plate(optics: Optics, thickness_mm: float):
    if native:
        shifts, spread, reflection, abbe = native.plate(
            [optics.n_f, optics.n_d, optics.n_c], thickness_mm
        )
        return dict(
            shifts_um=list(shifts),
            spread_um=spread,
            reflectance_pct=reflection,
            abbe=abbe,
        )
    shifts = [
        1000 * thickness_mm * (n - 1) / n for n in (optics.n_f, optics.n_d, optics.n_c)
    ]
    return dict(
        shifts_um=shifts,
        spread_um=1000 * thickness_mm * (optics.n_f - optics.n_c) / (optics.n_f * optics.n_c),
        reflectance_pct=100 * ((optics.n_d - 1) / (optics.n_d + 1)) ** 2,
        abbe=(optics.n_d - 1) / (optics.n_f - optics.n_c),
    )


def uncertainties(stock, selected):
    # A chosen source replaces old measurement evidence for its property.
    record = stock.provenance
    for key, field in (("density", "density"), ("cte", "expansion")):
        evidence = getattr(record, field, None)
        selected.setdefault(key, evidence.standard_uncertainty if evidence else None)
    return selected["density"], selected["cte"]


def quote_status(stock: Stock, purchase_date: str | None):
    if stock.price_usd is None:
        return "Unpriced"
    p = stock.provenance
    if not purchase_date:
        return "Purchase date required" if p and p.quote_valid_until else "Estimate"
    if not p or not p.quote_date:
        return "Quote required"
    if purchase_date < p.quote_date:
        return "Quote not yet valid"
    if not p.quote_valid_until:
        return "Quote expiry unknown"
    if purchase_date > p.quote_valid_until:
        return "Quote expired"
    return "Valid quote"


def compare(design: Design):
    volume = (
        native.volume_mm3(design.outer_mm, design.inner_mm, design.length_mm)
        if native
        else (
            pi
            * (design.outer_mm - design.inner_mm)
            * (design.outer_mm + design.inner_mm)
            * design.length_mm
            / 4
        )
    )
    rows = []
    end = design.end_temperature()
    for stock in design.stocks:
        source_checks = []
        comparison, selected = assess(stock, source_checks)
        density_u, cte_u = uncertainties(stock, selected)
        curve_result = None
        if stock.curve:
            curve_result = evaluate_curve(
                stock.curve,
                design.start_c,
                end,
                design.length_mm,
                stock.density_g_cm3,
                density_u,
            )
            mean_cte, reason = (
                (curve_result["mean_cte"], None)
                if curve_result
                else (None, "Outside CTE range")
            )
        else:
            mean_cte, reason = expansion(stock, design.start_c, end)
        if native:
            mass, movement = native.mass_and_motion(
                volume, stock.density_g_cm3, design.length_mm, design.delta_k, mean_cte
            )
        else:
            mass = volume / 1000 * stock.density_g_cm3
            movement = (
                None
                if mean_cte is None
                else design.length_mm * design.delta_k * mean_cte / 1000
            )
        mass_u = volume / 1000 * density_u if density_u is not None else None
        drift_u = (design.length_mm * abs(design.delta_k) * cte_u / 1000
                   if movement is not None and cte_u is not None else None)
        if curve_result:
            drift_u = curve_result["movement_u_um"]
            if curve_result["peak_c"] == end or curve_result["peak_um"] < abs(movement):
                curve_result.update(peak_um=abs(movement), peak_c=end)
        peak = (
            curve_result["peak_um"]
            if curve_result
            else (abs(movement) if movement is not None else None)
        )
        optical = (
            plate(stock.optics, design.length_mm)
            if stock.optics and design.shape == "window"
            else None
        )
        stack_result = stack(design, stock, CATALOG)
        bench = bench_result(design, stock, movement, stack_result)
        quote = quote_status(stock, design.purchase_date)
        cost, plan = order(design, stock, quote)
        exceeded, missing = [], source_checks
        for label, value, limit in [
            ("Mass", mass, design.mass_limit_g),
            ("Drift", peak, design.movement_limit_um),
            ("Cost", cost, design.budget_usd),
        ]:
            if value is None:
                reason_missing = label
                if label == "Cost":
                    reason_missing = (plan or {}).get("issue", quote if quote != "Unpriced" else label)
                missing.append(reason_missing)
            elif abs(value) > limit:
                exceeded.append(label)
        if design.shape == "window" and not optical:
            missing.append("Optics")
        for label, value, uncertainty, limit in [
            ("Mass", mass, mass_u, design.mass_limit_g),
            ("Drift", peak, drift_u, design.movement_limit_um),
        ]:
            if (
                label not in exceeded
                and uncertainty is not None
                and abs(value) <= limit < abs(value) + uncertainty
            ):
                missing.append(f"{label} margin at 1σ")
        identity_report = screen(stock, design, missing, exceeded)
        status = review_status(stock)
        if status in ("stale", "disputed") or (
            design.require_review and status != "accepted"
        ):
            missing.append(f"Source review ({status})")
        thermal = stock.thermal
        diffusivity = (
            (
                native.diffusivity(thermal.conductivity_w_mk, stock.density_g_cm3,
                                   thermal.heat_capacity_j_kgk)
                if native
                else thermal.conductivity_w_mk
                / (stock.density_g_cm3 * 1000 * thermal.heat_capacity_j_kgk)
            )
            if thermal
            else None
        )
        moles = {c.name: c.mass_pct / c.molar_g_mol for c in stock.composition}
        total = sum(moles.values())
        rows.append(
            dict(
                stack=stack_result,
                bench=bench,
                source_comparison=comparison,
                identity_report=identity_report,
                review_status=status,
                review_authenticated=bool(stock.review and stock.review.event_id and status != "stale"),
                evidence_profile=evidence_profile(stock),
                composition_bounds=stock.specification.bounds()
                if stock.specification
                else [],
                diffusivity_m2_s=curve_result.get("diffusivity_m2_s")
                if curve_result
                else diffusivity,
                curve_result=curve_result,
                peak_um=peak,
                optical=optical,
                mean_cte=mean_cte,
                drift_issue=reason,
                mass_g=mass,
                mass_u_g=mass_u,
                movement_u_um=drift_u,
                movement_um=movement,
                cost_usd=cost,
                procurement=plan,
                quote_status=quote,
                exceeded=exceeded,
                missing=missing,
                atomic_pct={name: 100 * n / total for name, n in moles.items()},
            )
        )
    return dict(
        engine="rust" if native else "python",
        solver="axisymmetric-10",
        equation_register=trace("axisymmetric-10"),
        volume_mm3=volume,
        rows=rows,
    )
