"""Independent Lean check of a frozen timing snapshot. No sensor readings."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from audit import check_values
from evidence import Digest
from materials import Label, Record

MAX = 2**53 - 1
Stamp = Annotated[int, Field(ge=0, le=MAX)]


class ClockBasis(Record):
    method: Literal["ptp", "ntp", "trigger"]
    reference: Label
    event: Label | None = None
    anchor_us: Stamp
    utc_us: Stamp
    rate_ppb: int = Field(ge=-1_000_000, le=1_000_000)
    residual_ppb: int = Field(ge=0, le=1_000_000)
    uncertainty_us: Stamp
    valid_for_us: int = Field(ge=0, le=86_400_000_000)

    @model_validator(mode="after")
    def event_scope(self):
        if (self.method == "trigger") != (self.event is not None):
            raise ValueError("Only trigger references require an event ID")
        return self


class ClockObservation(Record):
    t_us: Stamp
    age_ms: int = Field(ge=0, le=2000)
    lower_us: Stamp
    upper_us: Stamp
    offset_us: int | None = Field(default=None, ge=-MAX, le=MAX)
    uncertainty_us: Stamp | None = None
    sync: ClockBasis | None = None

    @model_validator(mode="after")
    def bounds(self):
        if self.sync:
            s = self.sync
            if self.offset_us is not None or self.uncertainty_us is not None:
                raise ValueError("Choose one clock model")
            dt = self.t_us - s.anchor_us
            if not 0 <= dt <= s.valid_for_us:
                raise ValueError("Reference expired or outside the observation window")
            shift, remainder = divmod(dt * s.rate_ppb, 10**9)
            center = s.utc_us + dt + shift
            radius = s.uncertainty_us + (dt * s.residual_ppb + remainder + 10**9 - 1) // 10**9
        else:
            if self.offset_us is None or self.uncertainty_us is None:
                raise ValueError("Missing timing evidence")
            center, radius = self.t_us + self.offset_us, self.uncertainty_us
        if not (0 <= center - radius <= center + radius <= MAX and self.lower_us <= self.upper_us):
            raise ValueError("Unsafe timing interval")
        return self

    def arguments(self):
        s = self.sync
        if s:
            return [self.t_us, s.anchor_us, s.utc_us, s.rate_ppb,
                    s.uncertainty_us, s.residual_ppb, s.valid_for_us]
        return [self.t_us, 0, self.offset_us, 0, self.uncertainty_us, 0, self.t_us]


class TimingReport(Record):
    capture_sha256: Digest
    expected_channels: int = Field(ge=2, le=64)
    channels: list[ClockObservation] = Field(min_length=2, max_length=64)
    tolerance_us: Stamp
    bound_us: Stamp

    @model_validator(mode="after")
    def complete(self):
        if self.expected_channels != len(self.channels):
            raise ValueError("Incomplete channel set")
        events = {(s.reference, s.event) if (s := c.sync) and s.method == "trigger" else None
                  for c in self.channels}
        if len(events) != 1:
            raise ValueError("Hardware triggers require a common reference and event")
        return self


def verify_timing(report: TimingReport):
    args = [report.tolerance_us]
    actual = {"bound_us": report.bound_us, "within_tolerance": int(report.bound_us <= report.tolerance_us)}
    for n, channel in enumerate(report.channels, 1):
        args.extend(channel.arguments())
        actual[f"channel_{n}_lower_us"] = channel.lower_us
        actual[f"channel_{n}_upper_us"] = channel.upper_us
    return check_values(report, args, actual, "clock-envelope-1", "submitted timing intervals",
                        None, ("timing",), integer=True)
