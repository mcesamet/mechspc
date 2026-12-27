"""Replay a mission and compare a bounded grid of radio and power choices offline."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/api"))
from mission import Mission, evaluate_mission


def load(path):
    if path.stat().st_size > 2_000_000:
        raise ValueError("Export a mission under 2 MB")
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("Expected a mission object")
    m = Mission.model_validate(document.get("mission", document))
    result = evaluate_mission(m)
    if "mission" in document:
        prior = document.get("result")
        if not isinstance(prior, dict):
            raise ValueError("Missing archived mission result")
        # Browser exports may drop .0 on integral floats. Compare those as numbers,
        # while keeping booleans distinct from numeric values.
        changes = sorted(
            k
            for k in set(prior) | set(result)
            if k not in prior or k not in result or not same(prior[k], result[k])
        )
        if changes:
            raise ValueError("Changed mission fields: " + ", ".join(changes))
    return m, result


def same(x, y):
    if type(x) in (float, int) and type(y) in (float, int):
        return x == y
    if type(x) is not type(y):
        return False
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(same(x[k], y[k]) for k in x)
    if isinstance(x, list):
        return len(x) == len(y) and all(same(a, b) for a, b in zip(x, y))
    return x == y


def circuit(m, link, resistance):
    # Only validated numeric scalars enter this generated netlist.
    if not 1e-6 <= resistance <= 1000:
        raise ValueError("Use a positive lead resistance from 1 µΩ through 1 kΩ")
    watts = max(
        slot.load_w + (link["bus_w"] if slot.transmit_min else 0) for slot in m.schedule
    )
    amps = watts / m.radio.voltage_v
    expected = m.radio.voltage_v - resistance * amps
    if expected <= 0:
        raise ValueError("Lead drop exhausts the available bus voltage")
    return (
        f"""MECHSPC peak load at nominal current
Vbus source 0 DC {m.radio.voltage_v:.16g}
Rwire source payload {resistance:.16g}
Idraw payload 0 DC {amps:.16g}
.control
op
set numdgt=15
print v(payload)
quit
.endc
.end
""",
        expected,
    )


def check_spice(m, link, resistance):
    deck, expected = circuit(m, link, resistance)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bus.cir"
        path.write_text(deck)
        result = subprocess.run(
            ["ngspice", "-n", "-b", "bus.cir"],
            cwd=folder,
            timeout=15,
            check=True,
            text=True,
            capture_output=True,
        )
    match = re.search(r"^v\(payload\)\s*=\s*([-+.\deE]+)\s*$", result.stdout, re.M)
    if not match or not math.isclose(
        float(match[1]), expected, rel_tol=1e-8, abs_tol=1e-10
    ):
        raise ArithmeticError("SPICE operating point differs from the DC calculation")
    return dict(deck=deck, expected_v=expected, simulated_v=float(match[1]))


def candidate_inputs(base, fraction, power, rate):
    doc = base.model_dump()
    for slot in doc["schedule"]:
        slot["transmit_min"] *= fraction
    doc["radio"].update(
        tx_w=power, bitrate_kbps=rate, duration_min=base.radio.duration_min * fraction
    )
    return doc


def case(args):
    base, fraction, power, rate, extra_db, solar_loss_pct = args
    doc = candidate_inputs(base, fraction, power, rate)
    candidate = Mission(**doc)
    result = evaluate_mission(candidate)
    doc.update(
        fade_db=base.fade_db + extra_db,
        panel_w=base.panel_w * (1 - solar_loss_pct / 100),
    )
    stress = evaluate_mission(Mission(**doc))
    return dict(
        fraction=fraction,
        tx_w=power,
        bitrate_kbps=rate,
        requested_mb=result["contact"]["requested_mb"],
        radio_wh=result["link"]["bus_w"] * candidate.radio.duration_min / 60,
        margin_db=stress["contact"]["adjusted_margin_db"],
        reserve_wh=stress["battery"]["reserve_margin_wh"],
        issues=sorted(set(result["issues"] + stress["issues"])),
    )


def search(m, workers, extra_db, solar_loss_pct):
    if not 0 <= extra_db <= 300 - m.fade_db or not 0 <= solar_loss_pct <= 100:
        raise ValueError("Check additional fade and solar derating")
    r = m.radio
    choices = list(
        product(
            (0.5, 0.75, 0.9375, 1),
            sorted({max(1e-6, r.tx_w * f) for f in (0.5, 0.75, 1)}),
            sorted({max(0.001, r.bitrate_kbps * f) for f in (0.5, 0.75, 1)}),
        )
    )
    args = [(m, *c, extra_db, solar_loss_pct) for c in choices]
    if workers == 1:
        results = list(map(case, args))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(case, args))
    feasible = [x for x in results if not x["issues"]]
    best = min(
        feasible, key=lambda x: (-x["requested_mb"], x["radio_wh"]), default=None
    )
    return dict(
        extra_fade_db=extra_db,
        solar_loss_pct=solar_loss_pct,
        candidates=results,
        feasible=len(feasible),
        best=best,
        best_mission=candidate_inputs(
            m, best["fraction"], best["tx_w"], best["bitrate_kbps"]
        )
        if best
        else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--extra-fade-db", type=float, default=1)
    parser.add_argument("--solar-loss-pct", type=float, default=10)
    parser.add_argument(
        "--lead-ohm", type=float, help="Run ngspice on the original peak load"
    )
    args = parser.parse_args()
    try:
        m, result = load(args.input)
        report = dict(
            mission=m.model_dump(),
            result=result,
            search=search(m, args.workers, args.extra_fade_db, args.solar_loss_pct),
        )
        if args.lead_ohm is not None:
            report["circuit"] = check_spice(m, result["link"], args.lead_ohm)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, ArithmeticError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
