"""Unit-explicit transfer of one run to the selected stock or load case."""
import csv
from hashlib import sha256
from io import StringIO
import math
from typing import Literal

from pydantic import Field

from materials import Label, Record


class Sample(Record):
    quantity: str
    value: float
    unit: str
    component: Label | None = None
    molar_g_mol: float | None = None


class Run(Record):
    format: Literal["mechspc.lab/1"]
    kind: Literal["measurement", "simulation", "model", "design"]
    stock: Label
    source: Label
    samples: list[Sample] = Field(min_length=1, max_length=56)


class FieldResult(Record):
    model: Literal["fixed-ends-1"]
    dolfinx: Label
    stock: Label
    length_m: float
    area_m2: float
    conductivity_w_mk: float
    heat_w: float = Field(gt=0, le=1e8)
    peak_rise_k: float
    analytic_peak_k: float
    meshes: list[dict]
    rise_k: list[float] = Field(min_length=65, max_length=65)


def read_csv(text):
    try:
        rows = csv.reader(StringIO(text), strict=True)
        if next(rows, []) != "kind,source,stock,quantity,value,unit,component,molar_g_mol".split(","):
            raise ValueError("Use the lab CSV header from Export lab CSV")
        run = {}
        samples = []
        for kind, source, stock, quantity, value, unit, component, molar in rows:
            identity = dict(kind=kind, source=source, stock=stock)
            if run and run != identity:
                raise ValueError("Use one run per file")
            run = identity
            samples.append(dict(quantity=quantity, value=float(value), unit=unit,
                                component=component or None, molar_g_mol=float(molar) if molar else None))
        return dict(format="mechspc.lab/1", samples=samples, **run)
    except csv.Error:
        raise ValueError("Invalid CSV quoting") from None


def field_run(base, stock, data):
    result = FieldResult.model_validate(data)
    length = base["length_mm"] / 1000
    area = math.pi * (base["outer_mm"]**2 - base["inner_mm"]**2) / 4e6
    thermal = stock["thermal"]
    if not thermal or not math.isclose(length, result.length_m) or not math.isclose(area, result.area_m2):
        raise ValueError("Check section area, length and constant thermal properties")
    k = thermal["conductivity_w_mk"]
    peak = result.heat_w * length / (8 * area * k)
    if (not math.isclose(k, result.conductivity_w_mk)
            or not math.isclose(peak, result.analytic_peak_k)
            or not math.isclose(peak, result.peak_rise_k)
            or any(not math.isclose(y, peak*i*(64-i)/1024, rel_tol=1e-8, abs_tol=1e-10)
                   for i, y in enumerate(result.rise_k))):
        raise ValueError("Inconsistent conductivity, peak or axial field")
    return Run(format="mechspc.lab/1", kind="simulation", stock=result.stock,
               source=f"FEniCSx {result.heat_w} W",
               samples=[Sample(quantity="temperature_change", value=peak, unit="K")])


SCALES = {
    "density": {"g/cm3": 1, "kg/m3": .001},
    "cte": {"um/m/K": 1, "1/K": 1e6},
    "temperature_change": {"K": 1},
    "conductivity": {"W/m/K": 1},
    "specific_heat": {"J/kg/K": 1},
    "temperature": {"degC": 1, "K": 1},
    "mass_fraction": {"%": 1, "1": 100},
}


def apply_run(base, data, kind, text, warnings):
    stock = base["stocks"][base["selected"]]
    if kind == "fenics":
        run = field_run(base, stock, data)
        warnings.append("Uniform screening case using peak rise. Spatial variation and constraints are discarded.")
    else:
        run = Run.model_validate(data)
    if run.stock != stock["name"]:
        raise ValueError("Select the matching stock first")
    values, components = {}, []
    for sample in run.samples:
        q = sample.quantity
        scale = SCALES.get(q, {}).get(sample.unit)
        if not scale or q in values:
            raise ValueError("Unknown quantity, incompatible unit or repeated reading")
        value = sample.value * scale
        if q == "mass_fraction":
            components.append(dict(name=sample.component, mass_pct=value, molar_g_mol=sample.molar_g_mol))
        elif sample.component is not None or sample.molar_g_mol is not None:
            raise ValueError("Only mass fractions take component fields")
        else:
            values[q] = value - 273.15 if (q, sample.unit) == ("temperature", "K") else value
    if components:
        if stock["specification"]:
            raise ValueError("Resolve composition specification before importing fractions")
        stock["composition"] = components
    if "temperature_change" in values:
        base["delta_k"] = values.pop("temperature_change")
    if "cte" in values and stock["end_cte"] is not None:
        raise ValueError("Resolve linear CTE before importing a scalar")
    for q, field, evidence in (("density", "density_g_cm3", "density"), ("cte", "cte_um_mk", "expansion")):
        if q in values:
            stock[field] = values.pop(q)
            stock["selections"] = [s for s in stock.get("selections", []) if s["quantity"] != q]
            if stock["provenance"]:
                stock["provenance"][evidence] = None
    if values:
        if set(values) != {"conductivity", "specific_heat", "temperature"}:
            raise ValueError("Supply conductivity, specific heat and temperature together")
        stock["thermal"] = dict(conductivity_w_mk=values["conductivity"],
                                heat_capacity_j_kgk=values["specific_heat"],
                                temperature_c=values["temperature"], reference=run.source)
        if stock["optics"]:
            stock["thermal"].update(glass=stock["name"], basis=run.kind)
            warnings.append("Thermal values come from this run. The glass catalog supplies only the base properties.")
    receipt = f"{run.kind} · {run.source} · {run.stock} · SHA256 {sha256(text.encode()).hexdigest()}"
    base["last_lab_import"] = receipt
    warnings.append(receipt)
    warnings.append("Verify units, identity and conditions. Replaced density and CTE lose prior measurement evidence. Check retained stock metadata.")
    return base
