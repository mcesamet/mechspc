"""Measure numerical errors through the running local radio and Lean APIs."""

import argparse
import csv
from fractions import Fraction
from http.client import HTTPConnection
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("frequency_mhz", "range_km", "load_ohm", "tx_w", "losses_db",
          "noise_k", "bandwidth_khz", "bitrate_kbps")
LIMITS = {
    "mismatch_db": ("relative", 2e-13),
    "path_loss_db": ("absolute dB", 2e-12),
    "received_dbm": ("absolute dB", 2e-12),
    "capacity_kbps": ("relative", 2e-13),
    "bpsk_ber": ("relative", 1e-10),
}


def calculate(port, path, payload):
    # No proxies, secrets, private projects or arbitrary destinations.
    connection = HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        connection.request("POST", "/api/" + path, json.dumps(payload, allow_nan=False),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"{path} returned {response.status}")
        return json.load(response)
    finally:
        connection.close()


def measure(port):
    results = {key: dict(metric=metric, limit=limit, max_error=0, exact_zero_required=0)
               for key, (metric, limit) in LIMITS.items()}
    cases = []
    live_count = 0
    max_relative = 0
    register = json.loads((ROOT / "services/api/equations.json").read_bytes())
    with (ROOT / "crates/core/tests/precision.csv").open() as source:
        for number, row in enumerate(csv.reader(source), 1):
            numbers = list(map(float, row))
            inputs = dict(phase_index=1, aperture_m=1, rolloff=0, radial_kms=0, tx_dbi=0,
                          rx_dbi=0, channel_khz=None, required_db=10, voltage_v=5,
                          efficiency_pct=50, overhead_w=1, duration_min=10, line_ohm=50,
                          **dict(zip(FIELDS, numbers[:8], strict=True)))
            report = calculate(port, "radio", inputs)
            if report["scenario"] != inputs:
                raise ValueError(f"Radio service altered case {number} inputs")
            check = calculate(port, "verify-radio", report)
            if (check["status"] != "agree" or len(check["checks"]) != 15 or
                    check["lean_version"] != register["lean_version"] or
                    check["register_revision"] != register["revision"]):
                raise ValueError(f"Unconfirmed radio calculation for case {number}")
            for item in check["checks"]:
                reference, actual = Fraction(item["exact"]), Fraction(item["actual"])
                if reference:
                    max_relative = max(max_relative, float(abs((actual - reference) / reference)))
                elif actual:
                    raise ValueError("Nonzero output for exact zero")
                live_count += 1
            errors = {}
            for field, target in zip(LIMITS, numbers[8:], strict=True):
                info = results[field]
                actual = report["budget"][field]
                error = abs(actual - target)
                if info["metric"] == "relative":
                    if target:
                        error /= abs(target)
                    else:
                        info["exact_zero_required"] += 1
                        if actual:
                            raise ValueError(f"Case {number} expected binary64 zero for {field}")
                if not math.isfinite(error) or error > info["limit"]:
                    raise ValueError(f"Reference mismatch on case {number}, field {field}, error {error}")
                info["max_error"] = max(info["max_error"], error)
                errors[field] = error
            cases.append(dict(case=number, errors=errors))
    if len(cases) != 10:
        raise ValueError("Expected ten reference cases")
    return dict(lean=register["lean_version"], revision=register["revision"],
                scope="Synthetic fixtures only. No measured engineering accuracy or human approval.",
                comparison="100-digit mpmath references rounded to binary64. Underflow to zero requires exact zero.",
                comparisons=len(cases) * len(LIMITS), results=results, cases=cases,
                lean_comparisons=live_count, lean_max_relative_error_against_rational=max_relative)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000, help="Local workbench port")
    print(json.dumps(measure(parser.parse_args().port), indent=2, allow_nan=False))
