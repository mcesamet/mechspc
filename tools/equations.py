"""Validate the SI expressions against exact vectors and pin their evidence."""

import ast
import csv
import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "services/api/equations.json"
PHYSICS = "crates/core/tests/physics.csv"
THERMAL = "verification/thermal.csv"
CALIBRATION = "verification/calibration.csv"
CURVE = "verification/curve.csv"
SOURCES = (
    CURVE, "verification/CurveVectors.lean", "apps/web/app/instruments/curve.ts", "tools/test_curve.mjs",
    CALIBRATION, "verification/CalibrationVectors.lean", "apps/web/app/instruments/calibration.ts",
    "tools/test_calibration.mjs",
    "crates/core/src/units.rs", "crates/core/tests/precision.csv", "tools/precision.py",
    "verification/Audit.lean", "services/api/audit.py",
    "verification/Timing.lean", "services/api/timing.py", "apps/web/app/instruments/acquisition.ts",
    "apps/web/app/strictJson.mjs", "apps/web/app/instruments/adapters.ts",
    "tools/industrial/clock.py", "services/api/confirmation.py", "services/api/access.py",
    THERMAL, "verification/ThermalVectors.lean", "services/api/temperature.py",
    "services/api/test_temperature.py",
    "services/api/polymers.py", "services/api/reference_index.py", "services/api/identities.json.gz",
    "services/api/evidence.py", "services/api/series.py",
    "services/api/camera.py", "services/api/glasses.json",
    "crates/core/src/lib.rs", "crates/core/src/radio.rs", "crates/native/src/lib.rs",
    "crates/radio/src/main.rs", "services/api/science.py", "services/api/procurement.py", "services/api/equations.py",
    "verification/Physics.lean", "verification/Vectors.lean", "lean-toolchain",
    PHYSICS, "crates/core/tests/physics.rs",
)
# Exponents in kg, m, s, K.
DIM = {
    "J/kg": (0, 2, -2, 0), "J/(kg K)": (0, 2, -2, -1),
    "W/(m K)": (1, 1, -3, -1), "m²/s": (0, 2, -1, 0),
    "1": (0, 0, 0, 0), "Hz": (0, 0, -1, 0), "s": (0, 0, 1, 0),
    "m": (0, 1, 0, 0), "m/s": (0, 1, -1, 0), "m³": (0, 3, 0, 0),
    "kg": (1, 0, 0, 0), "kg/m³": (1, -3, 0, 0), "W": (1, 2, -3, 0),
    "K²": (0, 0, 0, 2), "K": (0, 0, 0, 1), "1/K": (0, 0, 0, -1), "J": (1, 2, -2, 0),
    "J s": (1, 2, -1, 0), "J/K": (1, 2, -2, -1),
}


def calculate(node, values):
    """Interpret only rational arithmetic. Never execute register code."""
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return Fraction(node.value), DIM["1"]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        x, d = calculate(node.operand, values)
        return -x, d
    if isinstance(node, ast.BinOp):
        x, a = calculate(node.left, values)
        y, b = calculate(node.right, values)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            if a != b:
                raise ValueError("incompatible dimensions")
            return (x + y if isinstance(node.op, ast.Add) else x - y), a
        if isinstance(node.op, ast.Mult):
            return x * y, tuple(i + j for i, j in zip(a, b))
        if isinstance(node.op, ast.Div):
            return x / y, tuple(i - j for i, j in zip(a, b))
    raise ValueError(ast.dump(node))


def vectors(path, columns, minimum):
    with (ROOT / path).open() as f:
        rows = [list(map(Fraction, r)) for r in csv.reader(f)]
    assert len(rows) >= minimum and all(len(row) == columns for row in rows)
    return rows


def inputs(path, row):
    if path == CURVE:
        keys = "reported lowT highT lowCorrection highCorrection readingU lowU highU knotCorr"
        return dict(zip(keys.split(), row[:9], strict=True))
    if path == CALIBRATION:
        keys = "reported correction readingU statedU coverage corr"
        return dict(zip(keys.split(), row[:6], strict=True))
    if path == THERMAL:
        keys = "alpha0 alpha1 k0 k1 cp0 cp1 rho u vEnd cpStart cpEnd kEnd dT"
        return dict(zip(keys.split(), row[:13], strict=True))
    keys = "f r v n D a T B R P eta A t dT"
    raw = dict(zip(keys.split(), row[:14], strict=True))
    raw.update(blue=raw["n"] + Fraction(1, 64), red=raw["n"] - Fraction(1, 64))
    raw.update(V=1250, rho=Fraction("2.7"), L=20, alpha=23, z=2)
    return raw


def validate(data):
    assert (ROOT / "lean-toolchain").read_text().strip() == "leanprover/lean4:v" + data["lean_version"]
    items = data["equations"]
    proof = (ROOT / "verification/Physics.lean").read_text()
    assert len(items) == len({e["id"] for e in items})
    assert len({e["output"]["field"] for e in items}) == len(items)
    assert data["evidence"]["fixture"] == PHYSICS
    fixtures = {PHYSICS: vectors(PHYSICS, 30, 4), THERMAL: vectors(THERMAL, 16, 5),
                CALIBRATION: vectors(CALIBRATION, 8, 5), CURVE: vectors(CURVE, 11, 5)}
    expected = {(PHYSICS, i) for i in range(15, 31)} | {(THERMAL, i) for i in range(14, 17)}
    expected.update((CALIBRATION, i) for i in (7, 8))
    expected.update((CURVE, i) for i in (10, 11))
    assert len(items) == len(expected)
    assert {(e.get("fixture", PHYSICS), e["fixture_column"]) for e in items} == expected
    for e in items:
        assert e["owner_role"].strip()
        assert (e["reviewer"] is None) == (e["review_record"] is None)
        if e["reviewer"] is not None:
            assert e["reviewer"].strip() and e["review_record"].strip()
        assert e["version"] > 0 and e["latex"] and e["assumptions"]
        assert e["reference"] in ("docs/RADIO.md", "docs/GLASS.md", "docs/CAMERA.md", "docs/TEMPERATURE.md", "docs/CALIBRATION.md")
        assert (ROOT / e["reference"]).is_file()
        for kind, key in (("def", "definition"), ("theorem", "theorem")):
            assert re.search(rf"^{kind} {re.escape(e[key])}\b", proof, re.M), e["id"]
        path, symbol = e["implementation"].split("#")
        fixture = e.get("fixture", PHYSICS)
        keyword = {THERMAL: "def", CALIBRATION: "function", CURVE: "function"}.get(fixture, "fn")
        assert path in SOURCES and f"{keyword} {symbol}(" in (ROOT / path).read_text()
        if fixture in (THERMAL, CALIBRATION, CURVE):
            test, function = e["test"].split("#")
            assert test in SOURCES and f"{keyword} {function}(" in (ROOT / test).read_text()
        tree = ast.parse(e["expression_si"], mode="eval").body
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        assert names - data["constants"].keys() == set(e["inputs"])
        output = e["output"]
        for row in fixtures[fixture]:
            raw = inputs(fixture, row)
            values = {k: (Fraction(v), DIM[u]) for k, (v, u) in data["constants"].items()}
            for name in e["inputs"]:
                var = data["variables"][name]
                values[name] = raw[name] * Fraction(var["to_si"]), DIM[var["si"]]
            expected = row[e["fixture_column"] - 1] * Fraction(output["to_si"])
            assert calculate(tree, values) == (expected, DIM[output["si"]]), e["id"]


def revision(data):
    digest = hashlib.sha256(json.dumps(dict(data, revision=""), sort_keys=True).encode())
    for path in SOURCES:
        digest.update(path.encode())
        digest.update(hashlib.sha256((ROOT / path).read_bytes()).digest())
    return digest.hexdigest()


def check_release(release, data):
    """Compare the pinned compiler and Linux archive to GitHub's stable-release record."""
    version = data["lean_version"]
    if (release.get("draft") is not False or release.get("prerelease") is not False
            or release.get("tag_name") != f"v{version}"):
        raise ValueError(f"Review the stable Lean release before approving the pinned compiler {version}")
    archive = f"lean-{version}-linux.tar.zst"
    digests = [a.get("digest") for a in release["assets"] if a["name"] == archive]
    installer = (ROOT / "tools/install-lean.sh").read_text()
    pins = re.findall(r'echo "([0-9a-f]{64})  \$archive"', installer)
    if len(pins) != 1 or digests != ["sha256:" + pins[0]]:
        raise ValueError("Lean archive does not match the official SHA-256 digest")
    print("Stable Lean release and Linux archive match", version, pins[0])


if __name__ == "__main__":
    register = json.loads(REGISTER.read_text())
    validate(register)
    current = revision(register)
    if sys.argv[1:] == ["--check-release"]:
        check_release(json.load(sys.stdin), register)
    elif sys.argv[1:] == ["--refresh"]:
        register["revision"] = current
        REGISTER.write_text(json.dumps(register, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    elif sys.argv[1:]:
        sys.exit("Use --refresh or provide the stable release JSON on stdin with --check-release")
    if register["revision"] != current:
        sys.exit("Stale equation evidence. Review changes and follow docs/VERIFICATION.md")
    print("Checked SI dimensions, rational vectors and register", current)
