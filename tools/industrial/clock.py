"""Convert a recorded exchange into a bounded clock reference. Never set a clock."""

import json
import sys

from .mapping import fields, integer, label, parse, require

DAY_US = 86_400_000_000
BILLION = 10**9


def validate(sync, t=None):
    fields(sync, "method reference anchor_us utc_us rate_ppb residual_ppb uncertainty_us valid_for_us", "event")
    method = sync["method"]
    require(method in ("ntp", "ptp", "trigger"), "Unrecognized timing method")
    require((method == "trigger") == ("event" in sync), "Only triggers require an event")
    if method == "trigger":
        label(sync["event"])
    label(sync["reference"])
    base = integer(sync["utc_us"])
    anchor = integer(sync["anchor_us"])
    error = integer(sync["uncertainty_us"])
    rate = integer(sync["rate_ppb"], -1_000_000, 1_000_000)
    residual = integer(sync["residual_ppb"], 0, 1_000_000)
    expiry = integer(sync["valid_for_us"], 0, DAY_US)
    dt = 0 if t is None else integer(t) - anchor
    require(dt >= 0, "Source timestamp predates the clock reference")
    if dt <= expiry:
        shift, remainder = divmod(dt * rate, BILLION)
        radius = error + (dt * residual + remainder + BILLION - 1) // BILLION
        integer(base + dt + shift - radius)
        integer(base + dt + shift + radius)
    return sync  # Expired samples are retained, never given UTC bounds.


def reference(record):
    """Use nonnegative path delays, without assuming equal forward and return delay."""
    require(isinstance(record, dict), "Expected clock evidence")
    if record.get("method") == "trigger":
        return validate(record)
    fields(record, "method reference t1 t2 t3 t4 rate_ppb residual_ppb uncertainty_us valid_for_us")
    method = record["method"]
    require(method in ("ntp", "ptp"), "Expected ntp, ptp or trigger")
    a, b, c, d = (integer(record["t" + str(i)]) for i in range(1, 5))
    require(a <= d and b <= c, "Non-monotone exchange")
    rate = integer(record["rate_ppb"], -1_000_000, 1_000_000)
    residual = integer(record["residual_ppb"], 0, 1_000_000)
    error = integer(record["uncertainty_us"])
    # Shift the earlier inequality to the last *local* timestamp. Round
    # outwards, including for negative rates. All reference times must be UTC.
    if method == "ntp":  # local transmit, remote receive/send, local receive
        dt, anchor = d - a, d
        low = c - d
        high = b - a + (dt * (rate + residual) + BILLION - 1) // BILLION
    else:  # PTP Sync transmit/receive, Delay_Req transmit/receive
        dt, anchor = c - b, c
        low = a - b + dt * (rate - residual) // BILLION
        high = d - c
    require(dt <= DAY_US and low <= high, "Inconsistent or excessive exchange interval")
    middle = (low + high) // 2
    return validate(dict(method=method, reference=record["reference"], anchor_us=anchor,
                         utc_us=anchor + middle, rate_ppb=rate, residual_ppb=residual,
                         uncertainty_us=error + high - middle, valid_for_us=record["valid_for_us"]))


def main():
    try:
        raw = sys.stdin.buffer.read(4097)
        require(len(raw) <= 4096, "Evidence exceeds 4096 bytes")
        print(json.dumps(reference(parse(raw.decode("utf-8"))), ensure_ascii=True))
    except (ValueError, RecursionError) as exc:
        raise SystemExit(f"Invalid clock evidence: {exc}") from None


if __name__ == "__main__":
    main()
