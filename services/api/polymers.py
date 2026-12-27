"""Catalog identity links and condition-specific polymer screening."""
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import re
from typing import Annotated, Literal

from pydantic import Field, model_validator

from materials import Label, Record
from reference_index import index

Celsius = Annotated[float, Field(ge=-273.15, le=10000)]
Humidity = Annotated[float, Field(ge=0, le=100)]


@lru_cache(maxsize=2)
def lookup(kind):
    key = "code" if kind == "polymer" else "cas"
    return {row[key]: row for _, row in index()[kind]}


class MaterialIdentity(Record):
    kind: Literal["polymer", "chemical"]
    key: Label
    formula: Label | None = None

    @model_validator(mode="after")
    def check(self):
        if self.kind == "chemical":
            if not re.fullmatch(r"[1-9][0-9]{1,6}-[0-9]{2}-[0-9]", self.key):
                raise ValueError("Use a standard CAS number, not a database placeholder")
            digits = self.key.replace("-", "")
            if sum(i * int(d) for i, d in enumerate(digits[-2::-1], 1)) % 10 != int(digits[-1]):
                raise ValueError("CAS check digit mismatch")
        ref = lookup(self.kind).get(self.key)
        if not ref:
            raise ValueError("Unknown catalog identifier. Use an exact family code or CAS number")
        if self.formula is not None and self.formula != ref["formula"]:
            raise ValueError("Formula conflicts with or is absent from this catalog entry")
        return self


class PolymerEvidence(Record):
    family: Label
    grade: Label
    basis: Literal["measurement", "datasheet", "model"]
    reference: Label
    method: Label
    conditions: Label
    lower_c: Celsius
    upper_c: Celsius
    min_rh_pct: Humidity
    max_rh_pct: Humidity
    tg_c: Celsius
    tg_uncertainty_k: float = Field(ge=0, le=10000)
    degradation_c: Celsius | None = None

    @model_validator(mode="after")
    def check(self):
        if self.lower_c >= self.upper_c or self.min_rh_pct > self.max_rh_pct:
            raise ValueError("Check grade temperature and relative humidity bounds")
        if self.threshold() < Decimal("-273.15"):
            raise ValueError("Transition interval extends below absolute zero")
        if self.degradation_c is not None and self.degradation_c <= self.tg_c:
            raise ValueError("Check degradation onset against glass transition")
        return self

    def threshold(self):
        return Decimal(str(self.tg_c)) - Decimal(str(self.tg_uncertainty_k))


def check_link(identity, evidence, provenance):
    if not identity or identity.kind != "polymer" or identity.key != evidence.family:
        raise ValueError("Grade evidence requires a matching polymer family")
    if provenance and provenance.grade != evidence.grade:
        raise ValueError("Grade conflicts with stock provenance")


def screen(stock, design, missing, exceeded):
    identity = stock.identity
    if not identity:
        return None
    ref = lookup(identity.kind)[identity.key]
    report = dict(name=ref["name"], key=identity.key, formula=ref["formula"], kind=identity.kind)
    if identity.kind == "chemical":
        return report
    grade = stock.polymer
    if not grade:
        missing.append("Polymer grade evidence required")
        return report
    low, high = sorted((design.start_c, design.end_temperature()))
    margin = grade.threshold() - Decimal(str(high))
    rh = design.humidity_pct
    report.update(grade=grade.grade, basis=grade.basis, tg_margin_k=float(margin),
                  path_min_c=low, path_max_c=high, humidity_pct=rh)
    if grade.basis == "model":
        missing.append("Verify model-extracted grade evidence")
    if low < grade.lower_c or high > grade.upper_c:
        missing.append("Outside grade temperature evidence")
    if rh is None:
        missing.append("Relative humidity required")
    elif not grade.min_rh_pct <= rh <= grade.max_rh_pct:
        missing.append("Outside grade humidity evidence")
    if margin <= 0:
        missing.append("Glass transition requires engineering review")
    if grade.degradation_c is not None and high >= grade.degradation_c:
        exceeded.append("Reported degradation onset")
    return report


class Transfer(Record):
    format: Literal["mechspc.polymer/1"]
    stock: Label
    evidence: PolymerEvidence


def apply_evidence(base, data, text, warnings):
    transfer = Transfer.model_validate(data)
    stock = base["stocks"][base["selected"]]
    if transfer.stock != stock["name"]:
        raise ValueError("Select the matching stock first")
    evidence = transfer.evidence
    prior = stock.get("polymer")
    if prior and prior["grade"] != evidence.grade:
        raise ValueError("Different grade. Add a separate stock for comparison")
    stock["polymer"] = evidence.model_dump()
    receipt = f"{evidence.basis} · {evidence.reference} · {transfer.stock} · SHA256 {sha256(text.encode()).hexdigest()}"
    base["last_lab_import"] = receipt
    warnings.extend([receipt, "Check grade, test conditions and transition uncertainty. Existing density and expansion values are retained."])
    return base
