"""Read back only the 17 by 9 steady square benchmark. Never invokes the solver."""
import argparse
import csv
import json
import math
from pathlib import Path

from twins.contract import digest, read_bytes, require


def table(name, headers):
    raw = read_bytes(name, 128000)
    # SU2 pads the quoted residual header with spaces after the closing quote.
    lines = raw.decode("ascii").splitlines()
    require(len(lines) >= 2, "Empty SU2 file")
    lines[0] = lines[0].rstrip()
    rows = list(csv.reader(lines, skipinitialspace=True, strict=True))
    require(rows[0] == headers and all(len(r) == 4 for r in rows[1:]), "Unexpected SU2 columns")
    return digest(raw), rows[1:]


def check(history, field):
    sha, records = table(history, ["Time_Iter", "Outer_Iter", "Inner_Iter", "rms[T]"])
    require(1 <= len(records) <= 100, "Unexpected iteration count")
    for i, (time, outer, inner, residual) in enumerate(records):
        require((int(time), int(outer), int(inner)) == (0, 0, i) and math.isfinite(float(residual)),
                "Missing or invalid iteration")
    last = float(records[-1][-1])
    field_sha, points = table(field, ["PointID", "x", "y", "Temperature"])
    require(len(points) == 153, "Incomplete grid")
    errors = []
    for i, (point, x, y, value) in enumerate(points):
        require(int(point) == i and float(x) == (i % 17)/16 and float(y) == (i // 17)/8,
                "Unexpected point order or coordinate")
        temperature = 300 * float(value)
        require(math.isfinite(temperature), "Nonfinite temperature")
        errors.append(temperature - (300 + 20 * float(x)))
    peak = max(map(abs, errors))
    return dict(format="mechspc.square-check/1", history_sha256=sha, field_sha256=field_sha,
                iterations=len(records), final_rms_T_column=last, nodes=len(points),
                max_error_K=peak, mean_error_K=math.fsum(errors)/len(errors),
                meets_fixture_limits=last <= -14 and peak <= 5e-5, physical_validation=False)


if __name__ == "__main__":
    examples = Path(__file__).resolve().parents[1] / "docs/examples"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=examples / "su2-history.csv")
    parser.add_argument("--field", type=Path, default=examples / "su2-field.csv")
    args = parser.parse_args()
    report = check(args.history, args.field)
    print(json.dumps(report, allow_nan=False))
    if not report["meets_fixture_limits"]:
        raise SystemExit("Unconverged or outside the square fixture tolerance")
