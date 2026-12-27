"""Property-level source comparison and explicit decisions for scalar data."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from typing import Literal, Annotated

from pydantic import Field, model_validator

from materials import Record, Label

Property = Literal["density", "cte"]
FIELDS = {"density": "density_g_cm3", "cte": "cte_um_mk"}
UNITS = {
    "density": {"kg/m3": "0.001", "g/cm3": "1", "kg/L": "1", "g/L": "0.001"},
    "cte": {"1/K": "1000000", "um/m/K": "1", "ppm/K": "1", "ppm/degC": "1"},
}
Digest = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]


class Reading(Record):
    quantity: Property
    value: float
    unit: Label
    uncertainty: float | None = Field(default=None, ge=0)
    source: str = Field(min_length=1, max_length=300)
    revision: Label
    issued: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    method: Label
    conditions: Label
    license: Label

    def normalized(self):
        scale = Decimal(UNITS[self.quantity][self.unit])
        return (Decimal(str(self.value)) * scale,
                None if self.uncertainty is None else Decimal(str(self.uncertainty)) * scale)

    @model_validator(mode="after")
    def check(self):
        if self.issued:
            date.fromisoformat(self.issued)
        if self.unit not in UNITS[self.quantity]:
            raise ValueError("Unsupported unit for this property")
        v, u = self.normalized()
        low, high = (Decimal("0.000001"), 1000000) if self.quantity == "density" else (-10000, 10000)
        if not low <= v <= high or u is not None and u > high:
            raise ValueError("Converted reading or uncertainty outside property range")
        return self


class Selection(Record):
    quantity: Property
    index: int = Field(ge=0, le=31)
    rationale: str = Field(min_length=1, max_length=300)
    snapshot: Digest


def digest(readings):
    return sha256(json.dumps(readings, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check_sources(stock):
    seen = set()
    for item in stock.readings:
        if item.quantity == "cte" and (stock.curve or stock.end_cte is not None):
            raise ValueError("Keep scalar CTE sources on a separate constant-coefficient stock")
        key = item.quantity, item.source, item.revision, item.method, item.conditions
        if key in seen:
            raise ValueError("Repeated property and source revision. Check the original record")
        seen.add(key)
    if len({s.quantity for s in stock.selections}) != len(stock.selections):
        raise ValueError("Choose only one source per property")


def assess(stock, missing):
    reports, uncertainties = [], {}
    for quantity, field in FIELDS.items():
        entries = [(i, r) for i, r in enumerate(stock.readings) if r.quantity == quantity]
        if not entries:
            continue
        values = [r.normalized() for _, r in entries]
        nominal = getattr(stock, field)
        lower = max(v - (u or 0) for v, u in values)
        upper = min(v + (u or 0) for v, u in values)
        flags = []
        if len({r.conditions for _, r in entries}) > 1:
            flags.append("Different conditions")
        elif lower > upper:
            flags.append("Values differ without uncertainty" if any(u is None for _, u in values)
                         else "Uncertainty intervals do not overlap")
        if nominal is None or all(float(v) != nominal for v, _ in values):
            flags.append("Draft differs from sources")
        choice = next((s for s in stock.selections if s.quantity == quantity), None)
        snapshot = digest([r.model_dump() for _, r in entries])
        selected = next((r for i, r in entries if choice and i == choice.index), None)
        resolved = False
        if choice:
            if (selected and snapshot == choice.snapshot and float(selected.normalized()[0]) == nominal):
                resolved = True
                u = selected.normalized()[1]
                uncertainties[quantity] = float(u) if u is not None else None
            else:
                flags.append("Previous selection is stale")
        if flags and not resolved:
            missing.append(f"Review {quantity} sources")
        reports.append(dict(quantity=quantity, flags=flags, resolved=resolved, snapshot=snapshot,
                            values=[dict(index=i, value=float(v), uncertainty=None if u is None else float(u))
                                    for (i, _), (v, u) in zip(entries, values)]))
    return reports, uncertainties


class EvidenceBatch(Record):
    format: Literal["mechspc.evidence/1"]
    stock: Label
    readings: list[Reading] = Field(min_length=1, max_length=32)


class SelectSource(Selection):
    stock: Label


def transfer(base, data, kind, warnings):
    stock = base["stocks"][base["selected"]]
    request = (EvidenceBatch if kind == "evidence" else SelectSource).model_validate(data)
    if request.stock != stock["name"]:
        raise ValueError("Select the matching stock first")
    readings = stock.setdefault("readings", [])
    if kind == "evidence":
        readings.extend(r.model_dump() for r in request.readings)
        warnings.append("Adds source records only. Confirm license terms and inspect differences before selecting a value.")
    else:
        q = request.quantity
        item = readings[request.index]
        cohort = [r for r in readings if r["quantity"] == q]
        if item["quantity"] != q or digest(cohort) != request.snapshot:
            raise ValueError("Refresh the source comparison before selecting")
        stock[FIELDS[q]] = float(Reading.model_validate(item).normalized()[0])
        if stock["provenance"]:
            stock["provenance"]["density" if q == "density" else "expansion"] = None
        stock["selections"] = [s for s in stock.get("selections", []) if s["quantity"] != q]
        stock["selections"].append(request.model_dump(exclude={"stock"}))
        warnings.append("Replaces the active scalar and its measurement evidence. Recheck conditions and any prior review.")
    return base
