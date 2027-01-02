"""Material specifications, stock-bound review records and CSV ingestion."""

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, allow_inf_nan=False, str_strip_whitespace=True
    )


Label = Annotated[str, Field(min_length=1, max_length=80)]
Positive = Annotated[float, Field(ge=0.000001, le=1e6)]
Percent = Annotated[float, Field(ge=0, le=100)]


class Band(Record):
    name: Label
    low: Percent
    high: Percent


class Specification(Record):
    basis: Literal["mass", "atomic"]
    bands: list[Band] = Field(min_length=1, max_length=50)
    balance: Label | None = None

    @model_validator(mode="after")
    def validate_bounds(self):
        names = [b.name.casefold() for b in self.bands]
        if self.balance:
            names.append(self.balance.casefold())
        if len(set(names)) != len(names):
            raise ValueError("Each component and balance must be distinct")
        if any(b.low > b.high for b in self.bands):
            raise ValueError("Minimum exceeds maximum in composition")
        self.bounds()
        return self

    def bounds(self):
        """Project the interval box intersected with sum(x) = 100 onto each axis."""
        parts = [
            (b.name, Decimal(str(b.low)), Decimal(str(b.high))) for b in self.bands
        ]
        if self.balance:
            parts.append((self.balance, Decimal(0), Decimal(100)))
        low = sum(a for _, a, _ in parts)
        high = sum(b for _, _, b in parts)
        if not low <= 100 <= high:
            raise ValueError("Composition intervals cannot total 100%")
        return [
            dict(
                name=name,
                low=float(max(a, 100 - (high - b))),
                high=float(min(b, 100 - (low - a))),
            )
            for name, a, b in parts
        ]


class Thermal(Record):
    conductivity_w_mk: Positive
    heat_capacity_j_kgk: Positive
    temperature_c: float = Field(ge=-273.15, le=10000)
    reference: Label


class Decision(Record):
    author: Label
    reviewer: Label
    decision: Literal["accepted", "disputed"]
    notes: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def distinct(self):
        if self.author.casefold() == self.reviewer.casefold():
            raise ValueError("Reviewer must differ from the data author")
        return self


class Review(Decision):
    event_id: str | None = Field(default=None, pattern="^[0-9a-f]{32}$",
                                 exclude_if=lambda value: value is None)
    recorded: str
    snapshot: str = Field(pattern="^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def valid_date(self):
        date.fromisoformat(self.recorded)
        return self


def fingerprint(stock, review: dict):
    data = {
        "stock": stock.model_dump(exclude={"review", "library_origin"}),
        "review": review,
    }
    # Preserve reviews of records created before curves were supported.
    if stock.curve is None:
        data["stock"].pop("curve", None)
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def review_status(stock):
    if not stock.review:
        return "unreviewed"
    if stock.review.snapshot != fingerprint(
        stock, stock.review.model_dump(exclude={"snapshot"})
    ):
        return "stale"
    # The MCP client imports these models and runs unreviewed reference cases
    # without the API or database dependencies.
    from access import configured
    from review_log import current_review

    if stock.review.event_id:
        if not current_review(fingerprint(stock, {}), stock.review):
            return "stale"
    elif configured():
        return "stale"
    return stock.review.decision
