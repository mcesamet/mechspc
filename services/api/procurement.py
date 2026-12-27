"""Independent orders of cylindrical stock. One bar or tube per pack."""
from decimal import Decimal
from fractions import Fraction
from typing import Annotated

from pydantic import Field, model_validator

from materials import Positive, Record

Allowance = Annotated[float, Field(ge=0, le=1e6)]
Charge = Annotated[float, Field(ge=0, le=1e7)]


class Pack(Record):
    bar_length_mm: Positive
    bar_outer_mm: Positive
    bar_inner_mm: Allowance
    trim_mm: Allowance
    kerf_mm: Allowance
    minimum_packs: int = Field(ge=1, le=1_000_000)
    shipping_usd: Charge
    setup_usd: Charge
    machining_usd: Charge

    @model_validator(mode="after")
    def check(self):
        if self.bar_inner_mm >= self.bar_outer_mm or self.trim_mm >= self.bar_length_mm:
            raise ValueError("Stock needs positive wall thickness and usable length")
        return self


def exact(value):
    # Use the submitted decimal representation for cut boundaries and currency.
    return Fraction(str(value))


def order(design, stock, quote):
    eligible = quote in ("Estimate", "Valid quote")
    pack = stock.pack
    count = design.quantity
    if pack is None:
        if count > 1:
            return None, {"issue": "Pack terms required"}
        return (float(Decimal(str(stock.price_usd)) + Decimal(str(design.shared_usd)))
                if eligible else None), None

    if pack.bar_outer_mm < design.outer_mm or pack.bar_inner_mm > design.inner_mm:
        return None, {"issue": "Stock section cannot contain part"}
    length = exact(pack.bar_length_mm)
    usable = length - exact(pack.trim_mm)
    pitch = exact(design.length_mm) + exact(pack.kerf_mm)
    yield_per_bar = usable // pitch
    if not yield_per_bar:
        return None, {"issue": "Insufficient usable length"}
    opened = (count + yield_per_bar - 1) // yield_per_bar
    bought = max(opened, pack.minimum_packs)
    section = exact(pack.bar_outer_mm)**2 - exact(pack.bar_inner_mm)**2
    part_section = exact(design.outer_mm)**2 - exact(design.inner_mm)**2
    finished = count * exact(design.length_mm)
    plan = dict(
        parts_per_pack=yield_per_bar, opened_packs=opened, purchased_packs=bought,
        usable_per_pack_mm=float(usable),
        cut_loss_mm=float(opened * exact(pack.trim_mm) + count * exact(pack.kerf_mm)),
        remnant_mm=float(opened * usable - count * pitch),
        unopened_packs=bought - opened,
        utilization_pct=float(100 * part_section * finished / (bought * section * length)),
    )
    if not eligible:
        return None, plan
    material = bought * exact(stock.price_usd)
    machining = count * exact(pack.machining_usd)
    total = (material + machining + exact(pack.shipping_usd)
             + exact(pack.setup_usd) + exact(design.shared_usd))
    plan.update(material_usd=float(material), machining_total_usd=float(machining),
                unit_usd=float(total / count))
    return float(total), plan
