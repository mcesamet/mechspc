"""Finite trade studies using the same design contract as the workbench."""

from typing import Literal

from pydantic import Field, model_validator

from camera import binding
from science import Design, Record, compare


class Sweep(Record):
    design: Design
    parameter: Literal["delta_k", "length_mm", "outer_mm", "start_c"]
    low: float
    high: float
    count: int = Field(ge=2, le=101)

    @model_validator(mode="after")
    def validate_interval(self):
        if self.high <= self.low:
            raise ValueError("Upper bound must exceed lower bound")
        for value in (self.low, self.high):
            Design.model_validate({**self.design.model_dump(), self.parameter: value})
        return self


def dominates(a, b):
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def inspect_design(design: Design):
    result = compare(design)
    candidates = {}
    for i, row in enumerate(result["rows"]):
        row["binding"] = binding(design, design.stocks[i])
        mass, drift, cost = row["mass_g"], row["peak_um"], row["cost_usd"]
        row["margins"] = [
            design.mass_limit_g - mass,
            None if drift is None else design.movement_limit_um - abs(drift),
            None if cost is None else design.budget_usd - cost,
        ]
        if not row["missing"] and not row["exceeded"]:
            candidates[i] = (mass, abs(drift), cost)
    for i, row in enumerate(result["rows"]):
        row["dominated_by"] = [
            j
            for j, values in candidates.items()
            if i in candidates and dominates(values, candidates[i])
        ]
    return {"design": design, "result": result}


def run_study(study: Sweep):
    points = []
    for i in range(study.count):
        value = (
            study.high
            if i == study.count - 1
            else study.low + (study.high - study.low) * i / (study.count - 1)
        )
        # All allowed dimensions have convex input domains. Endpoints validated above.
        trial = study.design.model_copy(update={study.parameter: value})
        result = compare(trial)
        row = result["rows"][trial.selected]
        row.pop("atomic_pct")
        points.append({"value": value, **row})
    return {
        "solver": result["solver"],
        "equation_register": result["equation_register"],
        "points": points,
    }
